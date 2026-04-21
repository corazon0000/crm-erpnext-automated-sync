import duckdb
from minio import Minio
from minio.commonconfig import CopySource
import os

MINIO_HOST = "localhost:9000"
ACCESS_KEY = "minioadmin"
SECRET_KEY = "minioadmin"
BUCKET_NAME = "gudang-twenty"

OUTPUT_FOLDER = "minio_ducklake" 
LAKE_METADATA = f"{OUTPUT_FOLDER}/metadata.ducklake"
LAKE_DATA_PATH = f"{OUTPUT_FOLDER}/data"

if not os.path.exists(OUTPUT_FOLDER): os.makedirs(OUTPUT_FOLDER)
if not os.path.exists(LAKE_DATA_PATH): os.makedirs(LAKE_DATA_PATH)

client = Minio(MINIO_HOST, access_key=ACCESS_KEY, secret_key=SECRET_KEY, secure=False)

print("🕵️  Mengecek data baru di MinIO (Folder 'twenty/')...")
try:
    objects = client.list_objects(BUCKET_NAME, prefix="twenty/", recursive=True)
    new_files = [obj.object_name for obj in objects if obj.object_name.endswith('.json')]
except Exception as e:
    print(f"❌ Gagal konek MinIO: {e}")
    exit()

if not new_files:
    print("💤 Tidak ada data baru. Script selesai.")
    exit()

print(f"📦 Ditemukan {len(new_files)} file baru. Mulai proses ETL (International Phone Fix)...")

con = duckdb.connect() 
con.execute(f"""
    INSTALL httpfs; LOAD httpfs;
    SET s3_endpoint='{MINIO_HOST}';
    SET s3_access_key_id='{ACCESS_KEY}';
    SET s3_secret_access_key='{SECRET_KEY}';
    SET s3_use_ssl=false;
    SET s3_url_style='path';
""")
con.execute("INSTALL ducklake; LOAD ducklake;")
con.execute(f"ATTACH 'ducklake:{LAKE_METADATA}' AS my_lake (DATA_PATH '{LAKE_DATA_PATH}');")

try:
    print("🚀  Memasukkan data ke Table 'my_lake.events'...")

    con.execute("""
        CREATE TABLE IF NOT EXISTS my_lake.events (
            event_name VARCHAR,
            record_id VARCHAR,
            record_name VARCHAR,
            email VARCHAR,
            phone VARCHAR,
            amount DOUBLE,
            stage VARCHAR,
            company_id_ref VARCHAR, 
            person_id_ref VARCHAR,  
            processed_at TIMESTAMP
        );
    """)

    con.execute(f"""
        INSERT INTO my_lake.events
        SELECT 
            json_extract_string(content, '$.body.eventName') as event_name,
            
            COALESCE(
                json_extract_string(content, '$.body.record.id'),
                json_extract_string(content, '$.body.objectMetadata.id')
            ) as record_id,
            
            COALESCE(
                json_extract_string(content, '$.body.record.name.firstName') || ' ' || 
                json_extract_string(content, '$.body.record.name.lastName'),
                json_extract_string(content, '$.body.record.name')
            ) as record_name,
            
            COALESCE(
                json_extract_string(content, '$.body.record.emails.primaryEmail'), 
                json_extract_string(content, '$.body.record.emails[0].email')      
            ) as email,
            
            CASE 
                WHEN json_extract_string(content, '$.body.record.phones.primaryPhoneNumber') IS NOT NULL 
                THEN 
                    COALESCE(json_extract_string(content, '$.body.record.phones.primaryPhoneCallingCode'), '') || 
                    json_extract_string(content, '$.body.record.phones.primaryPhoneNumber')

                ELSE json_extract_string(content, '$.body.record.phones[0].number')
            END as phone,
            
            TRY_CAST(json_extract_string(content, '$.body.record.amount.amountMicros') AS DOUBLE) / 1000000 as amount,
            json_extract_string(content, '$.body.record.stage') as stage,
            
            json_extract_string(content, '$.body.record.companyId') as company_id_ref,
            json_extract_string(content, '$.body.record.pointOfContactId') as person_id_ref,
            
            current_timestamp as processed_at
        FROM read_text('s3://{BUCKET_NAME}/twenty/*/*.json');
    """)
    
    print("✅ Data berhasil masuk ke DuckLake.")

    print("🧹  Memindahkan file JSON MinIO ke folder 'archive'...")
    for file_path in new_files:
        new_path = file_path.replace("twenty/", "archive/", 1)
        client.copy_object(BUCKET_NAME, new_path, CopySource(BUCKET_NAME, file_path))
        client.remove_object(BUCKET_NAME, file_path)
    
    total = con.execute("SELECT count(*) FROM my_lake.events").fetchone()[0]
    print(f"🎉 Selesai! Total baris data di Lake: {total}")

except Exception as e:
    print(f"❌ Error: {e}")
finally:
    con.close()