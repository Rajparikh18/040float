import os
import netCDF4 as nc
import mysql.connector
import geohash
from datetime import datetime, timedelta

# --- 1. DATABASE CONNECTION SETTINGS ---
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'raj18',
    'database': 'ocean'
}

# --- 2. THE MAIN ETL SCRIPT ---
def process_and_load_file(filepath, cursor):
    """
    Reads a single .nc file, transforms its data, and loads it into the database.
    This version includes fixes for reading platform_number and handling masked data.
    """
    print(f"Processing file: {os.path.basename(filepath)}...")
    try:
        with nc.Dataset(filepath, 'r') as nc_file:
            # --- EXTRACT AND TRANSFORM METADATA ---
            platform_number = int(nc_file.variables['PLATFORM_NUMBER'][:].tobytes().decode('utf-8').strip())
            cycle_number = int(nc_file.variables['CYCLE_NUMBER'][0])
            ref_date_str = nc_file.variables['REFERENCE_DATE_TIME'][:].tobytes().decode('utf-8').strip()
            ref_date = datetime.strptime(ref_date_str, '%Y%m%d%H%M%S')
            juld = nc_file.variables['JULD'][0]
            profile_date = ref_date + timedelta(days=juld)
            latitude = nc_file.variables['LATITUDE'][0]
            longitude = nc_file.variables['LONGITUDE'][0]
            data_mode = nc_file.variables['DATA_MODE'][0].tobytes().decode('utf-8').strip()
            profile_geohash = geohash.encode(latitude, longitude)

            # --- LOAD METADATA INTO `profiles` TABLE ---
            profile_sql = "INSERT INTO profiles (platform_number, cycle_number, profile_date, latitude, longitude, data_mode, geohash) VALUES (%s, %s, %s, %s, %s, %s, %s)"
            profile_values = (platform_number, cycle_number, profile_date, latitude, longitude, data_mode, profile_geohash)
            cursor.execute(profile_sql, profile_values)
            profile_id = cursor.lastrowid
            print(f"  > Inserted into `profiles` table with ID: {profile_id}")

            # --- EXTRACT, TRANSFORM, AND LOAD MEASUREMENTS ---
            pressures = nc_file.variables['PRES_ADJUSTED'][:]
            temps = nc_file.variables['TEMP_ADJUSTED'][:]
            
            if 'PSAL_ADJUSTED' in nc_file.variables:
                salinities = nc_file.variables['PSAL_ADJUSTED'][:]
                salinities_qc_raw = nc_file.variables['PSAL_ADJUSTED_QC'][:].tobytes()
            else:
                salinities = [None] * len(pressures)
                salinities_qc_raw = b'9' * len(pressures)
                
            pressures_qc = [int(q) for q in nc_file.variables['PRES_ADJUSTED_QC'][:].tobytes().decode('utf-8', 'ignore').strip()]
            temps_qc = [int(q) for q in nc_file.variables['TEMP_ADJUSTED_QC'][:].tobytes().decode('utf-8', 'ignore').strip()]
            salinities_qc = [int(q) for q in salinities_qc_raw.decode('utf-8', 'ignore').strip()]
            
            measurements_to_insert = []
            for i in range(len(pressures)):
                pressure_val = pressures[i] if not pressures.mask[i] else None
                temp_val = temps[i] if not temps.mask[i] else None
                
                salinity_val = None
                if salinities[i] is not None:
                    if hasattr(salinities, 'mask') and not salinities.mask[i]:
                        salinity_val = salinities[i]
                    elif not hasattr(salinities, 'mask'):
                        salinity_val = salinities[i]

                measurements_to_insert.append((
                    profile_id, pressure_val, temp_val, salinity_val,
                    pressures_qc[i], temps_qc[i], salinities_qc[i]
                ))

            if measurements_to_insert:
                measurements_sql = "INSERT INTO measurements (profile_id, pressure_adjusted, temp_adjusted, psal_adjusted, pressure_adjusted_qc, temp_adjusted_qc, psal_adjusted_qc) VALUES (%s, %s, %s, %s, %s, %s, %s)"
                cursor.executemany(measurements_sql, measurements_to_insert)
                print(f"  > Inserted {len(measurements_to_insert)} rows into `measurements` table.")

    except Exception as e:
        print(f"ERROR processing file {os.path.basename(filepath)}: {e}")

if __name__ == '__main__':
    db_connection = None
    try:
        # Connect to the database
        db_connection = mysql.connector.connect(**DB_CONFIG)
        cursor = db_connection.cursor()
        print("Successfully connected to the database.")

        # Define the directory where your .nc files are stored
        data_directory = 'data'
        
        # Get a list of all .nc files in the directory
        nc_files = [f for f in os.listdir(data_directory) if f.endswith('.nc')]
        print(f"DEBUG: Looking for files in the full path: '{os.path.abspath(data_directory)}'")
        print(f"DEBUG: Files found: {nc_files}")
        print(f"Found {len(nc_files)} .nc files to process.")

        # Loop through each file and process it
        for filename in nc_files:
            filepath = os.path.join(data_directory, filename)
            process_and_load_file(filepath, cursor)
        
        # Commit the changes to the database
        db_connection.commit()
        print("\nAll files processed and data committed to the database.")

    except mysql.connector.Error as err:
        print(f"Database Error: {err}")
    
    finally:
        # Ensure the database connection is always closed
        if db_connection and db_connection.is_connected():
            cursor.close()
            db_connection.close()
            print("Database connection closed.")