# Ocean Data Processing and Query System

This repository contains tools for loading ocean profile data from NetCDF files into a MySQL database and querying that data using natural language.

## Data Injection

The `injectdata.py` and `injectdata2.py` scripts parse NetCDF `.nc` files (Argo-style) and insert profile metadata and measurements into a MySQL database.

### Prerequisites
- Python 3.8+
- MySQL server with a database named `ocean` and a user with write access
- Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

### Database Setup

Create the database (if not present):

```sql
CREATE DATABASE IF NOT EXISTS ocean CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### Running the Data Injection

```powershell
python injectdata2.py --host localhost --user root --password yourpassword --db ocean --paths data argo_data --create-tables
```

The script will walk the `data` and `argo_data` directories, parse `.nc` files, insert one row into `profiles` per file and multiple rows into `measurements` per pressure level.

### Notes
- The script looks for adjusted variables (`*_ADJUSTED`) first and falls back to unadjusted.
- Duplicate profiles (same platform_number, cycle_number and profile_date) are skipped.
- Geohash is generated to 7-character precision and stored in `profiles.geohash`.

## FloatChat: Natural Language Query System

FloatChat is a natural language interface for querying ocean data. It allows users to ask questions about ocean measurements in plain English and gets the relevant data from the MySQL database.

### Features

- Natural language understanding for ocean data queries
- Multiple implementation options:
  - Pattern-based: Using regex for simple queries (floatchat.py)
  - LLM-based: Using Mistral LLM via Ollama for more flexible understanding (floatchat_llm_fixed.py)
  - Gemini-based: Using Google's Gemini API for enhanced understanding (floatchat_gemini.py)
- Geocoding of location names to coordinates
- SQL query generation based on parsed natural language queries
- Automated dependency management and environment setup

### Installation for FloatChat

1. Ensure you have the required dependencies:
   ```
   pip install -r requirements.txt
   ```
2. Choose your implementation:
   - For the pattern-based implementation: No additional setup needed
   - For the LLM-based implementation: Install Ollama from [ollama.ai](https://ollama.ai)
   - For the Gemini-based implementation: Get a free API key from [Google AI Studio](https://makersuite.google.com/app/apikey)

### Using the Gemini API Implementation

The Gemini API implementation provides the most advanced natural language understanding capabilities with minimal setup:

1. Get a free API key from [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Set your API key as an environment variable:
   ```
   # On Windows
   setx GOOGLE_API_KEY "your_api_key_here"
   
   # On Linux/macOS
   export GOOGLE_API_KEY="your_api_key_here"
   ```
3. Run the launcher script:
   ```
   python floatchat_gemini_launcher.py
   ```

The launcher will check for the required dependencies and API key, then start the FloatChat application.

### Example Usage

#### Pattern-based implementation

```python
from floatchat import generate_sql_from_question

# Example query
question = "Show me temperature data from the Indian Ocean at 100m depth"
sql = generate_sql_from_question(question)
print(sql)
```

#### Gemini-based implementation

```python
from floatchat_gemini import generate_sql_from_question

# Example query
question = "What's the salinity in the Bay of Bengal between January and December 2000?"
sql = generate_sql_from_question(question)
print(sql)
```

### Testing

Run the test script to verify the Gemini implementation:

```
python test_floatchat_gemini.py
```

### Implementation Details

#### Pattern-based Parser (floatchat.py)

Uses regular expressions to extract location, measurement type, depth, and time range from natural language queries.

#### Gemini-based Parser (floatchat_gemini.py)

Uses Google's Gemini API to understand natural language queries and extract structured information. Features include:

- Robust error handling
- Fallback to regex parser if Gemini API fails
- Multiple JSON parsing strategies
- Geocoding for location names
- Free tier access with Google AI Studio API key

## Dependencies

- Python 3.8+
- PyMySQL
- Geopy (for geocoding)
- Requests (for API communication)
- NetCDF4 (for data injection)
- google-generativeai (for Gemini API implementation)
