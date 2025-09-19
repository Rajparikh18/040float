#!/usr/bin/env python3
"""
FloatChat - Pure LLM Implementation
A natural language to SQL converter for ocean data that relies entirely on LLM capabilities.
"""
import os
import sys
import json
import re
import pymysql
import google.generativeai as genai
from typing import Dict, Any, List, Optional, Tuple
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderUnavailable

# Database configuration
DB_CONFIG = {
    "host": "localhost",
    "user": "root", 
    "password": "raj18",
    "database": "ocean"
}

class FloatChatLLM:
    """
    A class that uses Google's Gemini LLM to directly process natural language queries
    about ocean data and convert them to SQL without hardcoded rules.
    """
    
    def __init__(self):
        """Initialize the FloatChat LLM processor with API configuration."""
        # Load API key from environment or .env file
        self.api_key = self._load_api_key()
        
        # Initialize LLM if API key is available
        if self.api_key:
            self._init_gemini()
        
        # Initialize geocoder for location resolution
        self.geolocator = Nominatim(user_agent="floatchat-pure-llm")
        
        # Initialize database connection
        self.db_connection = None
        self.db_cursor = None
    
    def _load_api_key(self) -> Optional[str]:
        """Load the Gemini API key from environment variables or .env file."""
        # First check environment variable
        api_key = os.environ.get("GOOGLE_API_KEY")
        
        # If not found, try to read from .env file
        if not api_key:
            try:
                env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
                if os.path.exists(env_path):
                    print("Reading API key from .env file...")
                    with open(env_path, 'r') as env_file:
                        for line in env_file:
                            line = line.strip()
                            if line.startswith('GOOGLE_API_KEY='):
                                api_key = line.split('=', 1)[1].strip().strip('"\'')
                                # Set environment variable for this session
                                os.environ["GOOGLE_API_KEY"] = api_key
                                print("API key loaded from .env file")
                                break
            except Exception as e:
                print(f"Error reading .env file: {e}")
        
        if not api_key:
            # Prompt the user for the API key
            print("\nCouldn't find GOOGLE_API_KEY in environment variables or .env file.")
            print("You can enter your API key now, or press Enter to continue without it.")
            user_input = input("Enter your Google API key: ").strip()
            
            if user_input:
                api_key = user_input
                os.environ["GOOGLE_API_KEY"] = api_key
                
                # Ask if the user wants to save it to .env file
                save = input("Do you want to save this API key to .env file for future use? (y/n): ")
                if save.lower() == 'y':
                    try:
                        env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
                        # Check if .env exists and if not, create it
                        if os.path.exists(env_path):
                            # Read existing content
                            with open(env_path, 'r') as env_file:
                                lines = env_file.readlines()
                            
                            # Replace or add the API key
                            found = False
                            for i, line in enumerate(lines):
                                if line.strip().startswith('GOOGLE_API_KEY='):
                                    lines[i] = f'GOOGLE_API_KEY={api_key}\n'
                                    found = True
                                    break
                            
                            if not found:
                                lines.append(f'GOOGLE_API_KEY={api_key}\n')
                            
                            # Write back the file
                            with open(env_path, 'w') as env_file:
                                env_file.writelines(lines)
                        else:
                            # Create new .env file
                            with open(env_path, 'w') as env_file:
                                env_file.write(f'GOOGLE_API_KEY={api_key}\n')
                        
                        print("API key saved to .env file")
                    except Exception as e:
                        print(f"Error saving API key to .env file: {e}")
        
        if not api_key:
            print("\nWARNING: GOOGLE_API_KEY is not set.")
            print("The application will not be able to use the LLM without an API key.")
            print("To set it permanently, run the following command in your terminal:")
            print("  setx GOOGLE_API_KEY your_api_key_here  # On Windows")
            print("  export GOOGLE_API_KEY=your_api_key_here  # On Linux/macOS\n")
        
        return api_key
    
    def _init_gemini(self):
        """Initialize the Gemini API client."""
        try:
            genai.configure(api_key=self.api_key)
            
            # Use a model with good free tier availability
            self.model_name = "gemini-1.5-flash"
            self.model = genai.GenerativeModel(self.model_name)
            
            # Test the model with a simple query
            response = self.model.generate_content("Hello, world!")
            print(f"Successfully connected to Gemini API using model: {self.model_name}")
        except Exception as e:
            print(f"Error initializing Gemini API: {e}")
            self.model = None
    
    def _get_db_schema(self) -> str:
        """Get the database schema to provide context to the LLM."""
        if not self.db_connection:
            try:
                self.db_connection = pymysql.connect(**DB_CONFIG)
                self.db_cursor = self.db_connection.cursor()
            except Exception as e:
                print(f"Error connecting to database: {e}")
                return "Error: Could not connect to database"
        
        schema_info = []
        
        try:
            # Get profiles table schema
            self.db_cursor.execute("DESCRIBE profiles")
            profiles_schema = self.db_cursor.fetchall()
            profiles_columns = [f"- {row[0]} ({row[1]}): {row[8] if len(row) > 8 else ''}" for row in profiles_schema]
            schema_info.append("Table: profiles\nColumns:\n" + "\n".join(profiles_columns))
            
            # Get measurements table schema
            self.db_cursor.execute("DESCRIBE measurements")
            measurements_schema = self.db_cursor.fetchall()
            measurements_columns = [f"- {row[0]} ({row[1]}): {row[8] if len(row) > 8 else ''}" for row in measurements_schema]
            schema_info.append("Table: measurements\nColumns:\n" + "\n".join(measurements_columns))
            
            # Get sample data ranges
            self.db_cursor.execute("SELECT MIN(latitude), MAX(latitude), MIN(longitude), MAX(longitude) FROM profiles")
            lat_min, lat_max, lon_min, lon_max = self.db_cursor.fetchone()
            schema_info.append(f"Coordinate ranges: Latitude {lat_min} to {lat_max}, Longitude {lon_min} to {lon_max}")
            
            # Get some statistics about temperature values
            self.db_cursor.execute("SELECT MIN(temp_adjusted), MAX(temp_adjusted), AVG(temp_adjusted) FROM measurements WHERE temp_adjusted < 99000")
            temp_min, temp_max, temp_avg = self.db_cursor.fetchone()
            schema_info.append(f"Temperature ranges: Min {temp_min}, Max {temp_max}, Avg {temp_avg}")
            schema_info.append("Note: Temperature values are stored in millidegrees and should be divided by 1000. Values of 99999 indicate missing data.")
            
            # Get some statistics about pressure (depth) values
            self.db_cursor.execute("SELECT MIN(pressure_adjusted), MAX(pressure_adjusted), AVG(pressure_adjusted) FROM measurements WHERE pressure_adjusted > 0")
            pres_min, pres_max, pres_avg = self.db_cursor.fetchone()
            schema_info.append(f"Pressure (depth) ranges: Min {pres_min}, Max {pres_max}, Avg {pres_avg}")
            
            # Get some statistics about salinity values
            self.db_cursor.execute("SELECT MIN(psal_adjusted), MAX(psal_adjusted), AVG(psal_adjusted) FROM measurements WHERE psal_adjusted > 0")
            psal_min, psal_max, psal_avg = self.db_cursor.fetchone()
            schema_info.append(f"Salinity ranges: Min {psal_min}, Max {psal_max}, Avg {psal_avg}")
            
            # Get time period coverage
            self.db_cursor.execute("SELECT MIN(profile_date), MAX(profile_date) FROM profiles")
            date_min, date_max = self.db_cursor.fetchone()
            schema_info.append(f"Time period coverage: {date_min} to {date_max}")
            
            # Get counts of profiles and measurements
            self.db_cursor.execute("SELECT COUNT(*) FROM profiles")
            profile_count = self.db_cursor.fetchone()[0]
            
            self.db_cursor.execute("SELECT COUNT(*) FROM measurements")
            measurement_count = self.db_cursor.fetchone()[0]
            
            schema_info.append(f"Data volume: {profile_count} profiles, {measurement_count} measurements")
            
            # Get platform numbers with data count
            self.db_cursor.execute("""
                SELECT platform_number, COUNT(*) as profile_count 
                FROM profiles 
                GROUP BY platform_number 
                ORDER BY profile_count DESC 
                LIMIT 5
            """)
            platforms = self.db_cursor.fetchall()
            platform_info = [f"- Platform {p[0]}: {p[1]} profiles" for p in platforms]
            schema_info.append("Top platforms by profile count:\n" + "\n".join(platform_info))
            
            # Get relationship information
            schema_info.append("Relationships: The 'measurements' table is related to 'profiles' via the profile_id foreign key")
            
            # Add quality flag information
            schema_info.append("""
Quality Control flags:
- temp_adjusted_qc, psal_adjusted_qc, pressure_adjusted_qc: Quality control flags (1=good, 2=probably good, 3=probably bad, 4=bad, 9=missing)
- For reliable data, filter with _qc IN (1, 2)
            """)
            
        except Exception as e:
            print(f"Error getting schema information: {e}")
            return "Error: Could not retrieve schema information"
        
        return "\n\n".join(schema_info)
    
    def get_coordinates(self, location_name: str) -> Optional[Tuple[float, float]]:
        """Get coordinates for a location using geocoding."""
        try:
            # Try geocoding with a 5-second timeout
            location = self.geolocator.geocode(location_name, timeout=5)
            
            if location:
                return (location.latitude, location.longitude)
            return None
        except (GeocoderTimedOut, GeocoderUnavailable) as e:
            print(f"Geocoding error: {e}")
            return None
        except Exception as e:
            print(f"Unexpected error during geocoding: {e}")
            return None
    
    def process_query(self, user_query: str) -> Dict[str, Any]:
        """
        Process a user's natural language query using the LLM.
        
        Args:
            user_query: The natural language query from the user
            
        Returns:
            A dictionary containing the processed query information
        """
        if not self.model:
            print("LLM model not available.")
            return {"error": "LLM model not available"}
        
        # Get database schema for context
        db_schema = self._get_db_schema()
        
        # Prepare the prompt for the LLM - using few-shot learning approach with examples
        prompt = f"""
You are a specialized system that converts natural language queries about ocean data into SQL queries.

DATABASE SCHEMA:
{db_schema}

IMPORTANT NOTES:
1. Temperature values in the database are stored in millidegrees and must be divided by 1000 for proper display.
2. Temperature values of 99999 represent missing data and should be excluded from calculations.
3. Quality control flags (temp_adjusted_qc, psal_adjusted_qc, pressure_adjusted_qc) should be used to filter reliable data (values 1 and 2 are reliable).
4. For location-based queries, you need to extract the location name for geocoding.
5. Profiles table contains metadata about each sampling event, while measurements table contains the actual measurements.
6. The measurements table is linked to profiles via profile_id.
7. The database only contains data from 1997 to 2004. If a query asks for data outside this range, modify the query to use the available data range and note this in your explanation.
8. The database primarily covers regions in the Pacific Ocean, Indian Ocean, and parts of the Atlantic, with latitudes between -63.76 and 0.54, and longitudes between -37.11 and 126.93.

EXAMPLES:

EXAMPLE QUERY 1: "What was the average sea temperature across all profiles?"
```json
{{
  "extracted_info": {{
    "intent": "average",
    "target": "temperature",
    "scope": "all profiles"
  }},
  "sql_query": "SELECT AVG(CASE WHEN m.temp_adjusted < 99000 THEN m.temp_adjusted/1000 ELSE NULL END) as avg_temperature FROM measurements m WHERE m.temp_adjusted_qc IN (1, 2);",
  "explanation": "This query calculates the average temperature across all measurements, dividing by 1000 to convert from millidegrees to degrees, and excluding missing data (values >= 99000). It also filters for reliable measurements using quality control flags."
}}
```

EXAMPLE QUERY 2: "How many unique floats are in this dataset?"
```json
{{
  "extracted_info": {{
    "intent": "count",
    "target": "unique platform_number",
    "scope": "all profiles"
  }},
  "sql_query": "SELECT COUNT(DISTINCT platform_number) as unique_floats FROM profiles;",
  "explanation": "This query counts the number of distinct platform_number values in the profiles table, which represents the number of unique floats in the dataset."
}}
```

EXAMPLE QUERY 3: "What is the maximum salinity recorded in the Pacific Ocean?"
```json
{{
  "extracted_info": {{
    "intent": "maximum",
    "target": "salinity",
    "location": "Pacific Ocean"
  }},
  "sql_query": "SELECT MAX(m.psal_adjusted) as max_salinity FROM profiles p JOIN measurements m ON p.id = m.profile_id WHERE /* Location constraint for: Pacific Ocean */ AND m.psal_adjusted_qc IN (1, 2);",
  "explanation": "This query finds the maximum salinity value in measurements that are associated with profiles located in the Pacific Ocean. The actual location constraint will be filled in after geocoding. It filters for reliable measurements using quality control flags."
}}
```

EXAMPLE QUERY 4: "What was the average temperature near Indonesia during January 2000?"
```json
{{
  "extracted_info": {{
    "intent": "average",
    "target": "temperature",
    "location": "Indonesia",
    "time_period": {{
      "month": 1,
      "year": 2000
    }}
  }},
  "sql_query": "SELECT AVG(CASE WHEN m.temp_adjusted < 99000 THEN m.temp_adjusted/1000 ELSE NULL END) as avg_temperature FROM profiles p JOIN measurements m ON p.id = m.profile_id WHERE /* Location constraint for: Indonesia */ AND p.profile_date BETWEEN '2000-01-01' AND '2000-01-31' AND m.temp_adjusted_qc IN (1, 2);",
  "explanation": "This query calculates the average temperature near Indonesia during January 2000. It joins the profiles and measurements tables, filters by location and date range, converts temperature from millidegrees to degrees, excludes missing data, and ensures data quality."
}}
```

EXAMPLE QUERY 5: "What are the temperature and salinity values at different depths for float 53553 in its 4th cycle?"
```json
{{
  "extracted_info": {{
    "intent": "list",
    "target": ["temperature", "salinity", "depth"],
    "platform_number": 53553,
    "cycle_number": 4
  }},
  "sql_query": "SELECT m.pressure_adjusted as depth, CASE WHEN m.temp_adjusted < 99000 THEN m.temp_adjusted/1000 ELSE NULL END as temperature, m.psal_adjusted as salinity FROM profiles p JOIN measurements m ON p.id = m.profile_id WHERE p.platform_number = 53553 AND p.cycle_number = 4 ORDER BY m.pressure_adjusted ASC;",
  "explanation": "This query retrieves the temperature, salinity, and depth measurements for float 53553 during its 4th cycle. It joins the profiles and measurements tables, filters by platform number and cycle number, and orders the results by depth (pressure) in ascending order."
}}
```

USER QUERY:
{user_query}

Please analyze this query and provide a JSON response with the following information:
1. "extracted_info": A dictionary of key information extracted from the query (target measurements, locations, constraints, etc.)
2. "sql_query": The SQL query that will answer this question
3. "explanation": A brief explanation of how the SQL query addresses the user's question

For location-based queries, include a comment like /* Location constraint for: [location_name] */ in the SQL. 
Always handle temperature values properly by dividing by 1000 and excluding values >= 99000.
Always filter for reliable measurements with quality control flags (IN (1, 2)).
Always use table aliases (p for profiles, m for measurements).

JSON RESPONSE:
"""
        
        try:
            # Send the prompt to the LLM
            response = self.model.generate_content(prompt)
            response_text = response.text
            
            # Extract JSON from the response
            json_match = re.search(r'```json\s*([\s\S]*?)\s*```', response_text)
            if json_match:
                json_str = json_match.group(1)
            else:
                # Try to find JSON without the code block markers
                json_str = response_text
            
            # Parse the JSON response
            parsed_response = json.loads(json_str)
            
            # If the response includes a location, try to get coordinates
            if 'extracted_info' in parsed_response and 'location' in parsed_response['extracted_info']:
                location = parsed_response['extracted_info']['location']
                coordinates = self.get_coordinates(location)
                
                if coordinates:
                    parsed_response['extracted_info']['coordinates'] = {
                        'latitude': coordinates[0],
                        'longitude': coordinates[1]
                    }
                    
                    # Update the SQL query with actual coordinates if needed
                    if 'sql_query' in parsed_response:
                        # Extract the latitude and longitude values
                        lat, lon = coordinates
                        
                        # Add a bounding box around the coordinates with a reasonable radius
                        # Use the LLM to determine the appropriate radius based on the location type
                        location_type_prompt = f"Is '{location}' an ocean, sea, bay, gulf, or a more specific location like a country or city? Answer with just one word: 'ocean' or 'specific'."
                        location_type_response = self.model.generate_content(location_type_prompt)
                        location_type = location_type_response.text.strip().lower()
                        
                        # Dynamically determine radius based on the LLM's assessment
                        if 'ocean' in location_type:
                            radius = 10.0  # Larger radius for oceanic features
                        else:
                            radius = 3.0   # Smaller radius for specific locations
                        
                        # Define the bounding box
                        lat_min = lat - radius
                        lat_max = lat + radius
                        lon_min = lon - radius
                        lon_max = lon + radius
                        
                        # Create the location constraint
                        location_constraint = f"p.latitude BETWEEN {lat_min} AND {lat_max} AND p.longitude BETWEEN {lon_min} AND {lon_max}"
                        
                        # Replace any placeholder location constraints with the actual coordinates
                        if "/* Location constraint for:" in parsed_response['sql_query']:
                            parsed_response['sql_query'] = re.sub(
                                r'/\* Location constraint for: .+? \*/',
                                location_constraint,
                                parsed_response['sql_query']
                            )
                        else:
                            # Ask the LLM to insert the location constraint in the proper place
                            sql_update_prompt = f"""
                            Here is an SQL query: 
                            
                            ```sql
                            {parsed_response['sql_query']}
                            ```
                            
                            I need to add this location constraint: `{location_constraint}`
                            
                            Return only the modified SQL query with the location constraint added in the correct place (in the WHERE clause, or creating a WHERE clause if none exists).
                            Do not include any explanation, just the SQL query.
                            """
                            
                            sql_update_response = self.model.generate_content(sql_update_prompt)
                            updated_sql = sql_update_response.text.strip()
                            
                            # Clean up the response - remove any code blocks or extra text
                            updated_sql = re.sub(r'```sql\s*([\s\S]*?)\s*```', r'\1', updated_sql)
                            updated_sql = updated_sql.strip()
                            
                            if updated_sql:
                                parsed_response['sql_query'] = updated_sql
            
            return parsed_response
            
        except Exception as e:
            print(f"Error processing query with LLM: {e}")
            return {"error": str(e)}
    
    def execute_sql(self, sql_query: str) -> Tuple[bool, Dict[str, Any]]:
        """
        Execute an SQL query on the database.
        
        Args:
            sql_query: The SQL query to execute
            
        Returns:
            A tuple of (success, results_dict) where results_dict contains:
                - columns: A list of column names
                - data: A list of rows (each row is a list of values)
                - summary: A summary of the results
                - error: Error message if any
        """
        if not self.db_connection:
            try:
                self.db_connection = pymysql.connect(**DB_CONFIG)
                self.db_cursor = self.db_connection.cursor()
            except Exception as e:
                print(f"Database error: {e}")
                return False, {"error": str(e)}
        
        try:
            self.db_cursor.execute(sql_query)
            
            # Get column names
            if self.db_cursor.description:
                columns = [column[0] for column in self.db_cursor.description]
            else:
                columns = []
            
            # Get data
            data = list(self.db_cursor.fetchall())
            
            # Generate a summary based on the results
            summary = self._generate_results_summary(columns, data, sql_query)
            
            return True, {
                "columns": columns,
                "data": data,
                "summary": summary
            }
        except Exception as e:
            print(f"Database error: {e}")
            return False, {"error": str(e)}
    
    def _generate_results_summary(self, columns: List[str], data: List[Tuple], sql_query: str) -> str:
        """
        Generate a human-readable summary of the query results.
        
        Args:
            columns: List of column names
            data: List of data rows
            sql_query: The SQL query that was executed
            
        Returns:
            A string summarizing the results
        """
        if not data:
            return "No results found."
        
        # Use the LLM to generate a summary if available
        if self.model:
            try:
                # Create a preview of the data (first 5 rows)
                data_preview = data[:5]
                data_str = "\n".join([", ".join([str(val) for val in row]) for row in data_preview])
                
                prompt = f"""
                I executed the following SQL query:
                
                ```sql
                {sql_query}
                ```
                
                The query returned {len(data)} rows with these columns:
                {", ".join(columns)}
                
                Here's a preview of the first few rows:
                {data_str}
                
                Please provide a concise, human-readable summary of these results in 1-2 sentences.
                Focus on the key insights or patterns in the data. If there are numeric values,
                mention any notable statistics like averages, min/max, or counts.
                """
                
                response = self.model.generate_content(prompt)
                return response.text.strip()
            except Exception as e:
                print(f"Error generating summary with LLM: {e}")
        
        # Fallback summary generation if LLM is not available
        row_count = len(data)
        if row_count == 1 and len(columns) == 1:
            # Single value result
            return f"Result: {data[0][0]}"
        else:
            # Multiple row result
            return f"Query returned {row_count} rows with columns: {', '.join(columns)}"
    
    def close(self):
        """Close database connection."""
        if self.db_connection:
            self.db_connection.close()

def main():
    """Main function to run the FloatChat CLI."""
    print("\n=== FloatChat with Pure LLM Processing ===")
    print("Ask questions about ocean data in natural language.")
    print("Type 'exit', 'quit', or 'q' to end the session.\n")
    
    floatchat = FloatChatLLM()
    
    while True:
        # Get user query
        user_query = input("\nAsk a question (or 'q' to quit): ")
        
        # Check for exit command
        if user_query.lower() in ['exit', 'quit', 'q']:
            print("Exiting...")
            print("Thank you for using FloatChat!")
            break
        
        # Process the query
        print("\nProcessing your question...")
        result = floatchat.process_query(user_query)
        
        # Check for errors
        if 'error' in result:
            print(f"Error: {result['error']}")
            continue
        
        # Display extracted information
        if 'extracted_info' in result:
            print("\n📊 Query Analysis:")
            extracted_info = result['extracted_info']
            
            # Format and display the extracted information in a readable way
            for key, value in extracted_info.items():
                # Special handling for coordinates to make them more readable
                if key == 'coordinates' and isinstance(value, dict):
                    lat = value.get('latitude', 'N/A')
                    lon = value.get('longitude', 'N/A')
                    print(f"  - {key}: ({lat}, {lon})")
                # Special handling for time_period to make it more readable
                elif key == 'time_period' and isinstance(value, dict):
                    time_str = ', '.join([f"{k}: {v}" for k, v in value.items()])
                    print(f"  - {key}: {time_str}")
                else:
                    print(f"  - {key}: {value}")
        
        # Display the generated SQL
        if 'sql_query' in result:
            print("\n💻 Generated SQL query:")
            print(result['sql_query'])
            
            # Ask if the user wants to execute the query
            execute = input("\nExecute this query? (y/n): ")
            if execute.lower() == 'y':
                print("\nExecuting query...")
                success, query_results = floatchat.execute_sql(result['sql_query'])
                
                if success:
                    if "error" in query_results:
                        print(f"\n❌ Query execution failed: {query_results['error']}")
                    else:
                        columns = query_results.get("columns", [])
                        data = query_results.get("data", [])
                        summary = query_results.get("summary", "")
                        
                        if data:
                            print("\n📋 Results:")
                            
                            # Calculate column widths based on content
                            col_widths = []
                            for i, col in enumerate(columns):
                                # Get the maximum width for this column (header or data)
                                col_data = [str(row[i]) for row in data]
                                max_width = max(len(col), max([len(x) for x in col_data]))
                                # Add some padding
                                col_widths.append(min(max_width + 2, 30))  # Cap at 30 chars
                            
                            # Print header row
                            header = "  ".join([col.ljust(width) for col, width in zip(columns, col_widths)])
                            print(header)
                            print("-" * len(header))
                            
                            # Print data rows
                            for row in data[:10]:  # Limit display to 10 rows
                                formatted_row = "  ".join([str(val).ljust(width) for val, width in zip(row, col_widths)])
                                print(formatted_row)
                            
                            # Show count of additional rows
                            if len(data) > 10:
                                print(f"\n...and {len(data) - 10} more rows.")
                            
                            # Show summary
                            if summary:
                                print(f"\n📝 Summary: {summary}")
                        else:
                            print("No results found.")
                else:
                    print(f"\n❌ Query execution failed: {query_results}")
        
        # Display explanation if available
        if 'explanation' in result:
            print("\n🔍 Explanation:")
            print(result['explanation'])
    
    # Clean up
    floatchat.close()

if __name__ == "__main__":
    main()
