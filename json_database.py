import json
import psycopg2
from datetime import datetime

# =========================================
# DATABASE CONFIG
# =========================================

DB_CONFIG = {
    "host": "localhost",
    "user": "postgres",
    "password": "Structure@785603",   # CHANGE THIS
    "port": "6000"                 # YOUR POSTGRES PORT
}

DB_NAME = "prothom_alo_db"

JSON_FILE_PATH = r"D:\another_project\prothom_alo_articles.json"

# =========================================
# CREATE DATABASE + TABLE + INSERT DATA
# =========================================

def create_and_populate_db():

    conn = None

    try:

        # =====================================
        # CONNECT TO DEFAULT POSTGRES DATABASE
        # =====================================

        conn = psycopg2.connect(
            dbname="postgres",
            **DB_CONFIG
        )

        conn.autocommit = True

        cur = conn.cursor()

        # =====================================
        # DROP OLD DATABASE
        # =====================================

        cur.execute(
            f"DROP DATABASE IF EXISTS {DB_NAME}"
        )

        # =====================================
        # CREATE NEW DATABASE
        # =====================================

        cur.execute(
            f"CREATE DATABASE {DB_NAME}"
        )

        print(f"[SUCCESS] Database '{DB_NAME}' created.")

        cur.close()
        conn.close()

        # =====================================
        # CONNECT TO NEW DATABASE
        # =====================================

        conn = psycopg2.connect(
            dbname=DB_NAME,
            **DB_CONFIG
        )

        conn.autocommit = False

        cur = conn.cursor()

        # =====================================
        # CREATE TABLE
        # =====================================

        create_table_query = """

        CREATE TABLE IF NOT EXISTS prothom_alo_articles (

            id SERIAL PRIMARY KEY,

            article_number VARCHAR(20),

            hash_id TEXT,

            article_url TEXT UNIQUE,

            headline TEXT,

            reporter_name TEXT,

            body_content TEXT,

            article_published_date DATE,

            article_published_time TIME,

            scraped_date DATE,

            scraped_time TIME,

            article_image TEXT,

            image_caption TEXT

        );

        """

        cur.execute(create_table_query)

        conn.commit()

        print("[SUCCESS] Table created.")

        # =====================================
        # LOAD JSON FILE
        # =====================================

        with open(
            JSON_FILE_PATH,
            "r",
            encoding="utf-8"
        ) as f:

            data = json.load(f)

        # =====================================
        # INSERT QUERY
        # =====================================

        insert_query = """

        INSERT INTO prothom_alo_articles (

            article_number,
            hash_id,
            article_url,
            headline,
            reporter_name,
            body_content,
            article_published_date,
            article_published_time,
            scraped_date,
            scraped_time,
            article_image,
            image_caption

        )

        VALUES (

            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s

        )

        ON CONFLICT (article_url)

        DO NOTHING;

        """

        # =====================================
        # INSERT DATA
        # =====================================

        inserted_count = 0

        for item in data:

            try:

                # =================================
                # DATE CONVERSION
                # =================================

                published_date = None
                scraped_date = None

                if item.get("article_published_date"):

                    published_date = datetime.strptime(
                        item.get("article_published_date"),
                        "%d-%m-%Y"
                    ).date()

                if item.get("scraped_date"):

                    scraped_date = datetime.strptime(
                        item.get("scraped_date"),
                        "%d-%m-%Y"
                    ).date()

                # =================================
                # VALUES
                # =================================

                values = (

                    item.get("Article_number"),

                    item.get("hash_id"),

                    item.get("article_url"),

                    item.get("headline"),

                    item.get("reporter_name"),

                    item.get("body_content"),

                    published_date,

                    item.get("article_published_time") or None,

                    scraped_date,

                    item.get("scraped_time") or None,

                    item.get("article_image"),

                    item.get("image_caption")

                )

                # =================================
                # EXECUTE INSERT
                # =================================

                cur.execute(
                    insert_query,
                    values
                )

                conn.commit()

                inserted_count += 1

                print(
                    f"[INSERTED] {inserted_count}"
                )

            except Exception as row_error:

                conn.rollback()

                print(
                    f"[ROW ERROR] {row_error}"
                )

                continue

        # =====================================
        # DONE
        # =====================================

        print(
            f"\n[SUCCESS] Total Inserted: {inserted_count}"
        )

    except Exception as e:

        print(f"[ERROR] {e}")

    finally:

        if conn:

            cur.close()

            conn.close()

            print("[DONE] Connection closed.")

# =========================================
# RUN
# =========================================

if __name__ == "__main__":

    create_and_populate_db()