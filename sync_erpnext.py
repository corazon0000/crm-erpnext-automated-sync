import duckdb
import time
import requests 
import json
import os

# --- KONFIGURASI ---
INPUT_FOLDER = "minio_ducklake"
METADATA_FILE = f"{INPUT_FOLDER}/metadata.ducklake"
HISTORY_DB = "sync_history.duckdb"

# [KONFIGURASI ERPNEXT KEVIN]
ERPNEXT_URL = "https://erpnextkevin.j.erpnext.com"
API_KEY = "ce76ef2c2139de7"
API_SECRET = "a0e79198b685ede"
COMPANY_NAME = "Corazon"  

print("🔌 Menghubungkan Engine...")
con = duckdb.connect()

try:
    con.execute("INSTALL ducklake; LOAD ducklake;")
except: pass

if not os.path.exists(METADATA_FILE):
    print(f"❌ Error: File metadata tidak ditemukan di {METADATA_FILE}")
    print("   Jalankan 'python minio_ducklake.py' dulu!")
    exit()

con.execute(f"ATTACH 'ducklake:{METADATA_FILE}' AS my_lake (DATA_PATH '{INPUT_FOLDER}/data');")
con.execute(f"ATTACH '{HISTORY_DB}' AS history_db")
con.execute("CREATE TABLE IF NOT EXISTS history_db.sent_orders (record_id VARCHAR PRIMARY KEY, sent_at TIMESTAMP);")

print("🔍 Menganalisis Data: Menggabungkan Opportunity + Company + Person...")

# LOGIKA BARU: Cari status TERBARU dulu, baru cek apakah itu 'CUSTOMER'
df_ready = con.execute(f"""
    WITH 
    master_company AS (
        SELECT record_id, record_name as nama_pt, email, phone
        FROM my_lake.events 
        WHERE event_name LIKE 'company%' AND record_name IS NOT NULL
        QUALIFY ROW_NUMBER() OVER (PARTITION BY record_id ORDER BY processed_at DESC) = 1
    ),
    master_person AS (
        SELECT record_id, record_name as nama_orang, email, phone
        FROM my_lake.events 
        WHERE event_name LIKE 'person%' AND record_name IS NOT NULL
        QUALIFY ROW_NUMBER() OVER (PARTITION BY record_id ORDER BY processed_at DESC) = 1
    ),
    master_deal AS (
        SELECT * FROM (
            SELECT *, 
                   ROW_NUMBER() OVER (PARTITION BY record_id ORDER BY processed_at DESC) as urutan
            FROM my_lake.events
            WHERE event_name LIKE 'opportunity%'
        )
        WHERE urutan = 1 -- Ambil data yang paling update di Twenty CRM
        AND UPPER(stage) = 'CUSTOMER' -- HANYA kirim jika status terbarunya adalah CUSTOMER
    )
    
    SELECT 
        d.record_id,
        d.record_name as opp_name,
        c.nama_pt,
        p.nama_orang,
        COALESCE(p.email, c.email) as final_email,
        COALESCE(p.phone, c.phone) as final_phone,
        d.amount,
        d.processed_at
    FROM master_deal d
    LEFT JOIN master_company c ON d.company_id_ref = c.record_id
    LEFT JOIN master_person p ON d.person_id_ref = p.record_id
    WHERE d.record_id NOT IN (SELECT record_id FROM history_db.sent_orders)
""").df()

if df_ready.empty:
    print("\n⚠️  Tidak ada data dengan status terbaru 'CUSTOMER' untuk dikirim.")
    exit()

print(f"💰 Ditemukan {len(df_ready)} Deal baru! Mulai kirim ke ERPNext...")

headers = {
    "Authorization": f"token {API_KEY}:{API_SECRET}",
    "Content-Type": "application/json"
}

for index, row in df_ready.iterrows():
    try:
        pt_final = row['nama_pt'] if row['nama_pt'] else "Customer Cash"
        tgl_transaksi = str(row['processed_at']).split()[0]
        
        print(f"\n📦 Memproses Deal: {row['opp_name']}")
        print(f"   🏢 Customer    : {pt_final}")
        print(f"   💰 Nilai       : Rp {row['amount']:,.0f}")

        # 1. AUTO-CREATE CUSTOMER
        payload_cust = {
            "doctype": "Customer",
            "customer_name": pt_final,
            "customer_type": "Company",
            "customer_group": "All Customer Groups",
            "territory": "All Territories"
        }
        requests.post(f"{ERPNEXT_URL}/api/resource/Customer", headers=headers, data=json.dumps(payload_cust))
        
        # 2. CREATE SALES ORDER
        payload_so = {
            "doctype": "Sales Order",
            "customer": pt_final,
            "company": COMPANY_NAME,  
            "transaction_date": tgl_transaksi,
            "delivery_date": tgl_transaksi,
            "items": [
                {
                    "item_code": "Jasa",
                    "qty": 1,
                    "rate": row['amount']
                }
            ],
            "remarks": f"Deal dari Twenty CRM.\nCP: {row['nama_orang']}\nEmail: {row['final_email']}\nHP: {row['final_phone']}"
        }

        response = requests.post(f"{ERPNEXT_URL}/api/resource/Sales Order", headers=headers, data=json.dumps(payload_so))

        if response.status_code == 200:
            no_so = response.json()['data']['name']
            print(f"   ✅ [SUKSES] Masuk ERPNext! No. SO: {no_so}")
            con.execute("INSERT INTO history_db.sent_orders VALUES (?, current_timestamp)", [row['record_id']])
        else:
            print(f"   ❌ [GAGAL] Code: {response.status_code}")
            print(f"   Error: {response.text}")

        time.sleep(1) 

    except Exception as e:
        print(f"   ❌ [ERROR SYSTEM] {e}")

print("-" * 30)
con.close()