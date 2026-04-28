import re

def convert_copy_to_insert(input_file, output_file):
    with open(input_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # Process COPY blocks
    def replace_copy(match):
        table_name = match.group(1)
        columns = match.group(2)
        
        # FIX: Map old backup column name to new database column name
        columns = columns.replace('current_path', 'shipment_path')
        
        data = match.group(3).strip()
        
        if not data or data == '\\.':
            return ""
            
        rows = data.split('\n')
        insert_statements = []
        
        # Batch inserts
        batch_size = 100
        for i in range(0, len(rows), batch_size):
            batch_rows = rows[i:i+batch_size]
            values = []
            for row in batch_rows:
                if row.strip() == '\\.': continue
                fields = row.split('\t')
                processed_fields = []
                for field in fields:
                    if field == '\\N':
                        processed_fields.append('NULL')
                    elif field.lower() == 't':
                        processed_fields.append('true')
                    elif field.lower() == 'f':
                        processed_fields.append('false')
                    elif field.replace('.','',1).isdigit():
                        # Keep numbers as numbers (no quotes)
                        processed_fields.append(field)
                    else:
                        # Escape single quotes and wrap in quotes
                        val = field.replace("'", "''")
                        processed_fields.append(f"'{val}'")
                values.append(f"({', '.join(processed_fields)})")
            
            if values:
                # Add parentheses around columns and handle conflicts!
                insert_statements.append(f"INSERT INTO {table_name} ({columns}) VALUES\n{',\n'.join(values)}\nON CONFLICT DO NOTHING;")
        
        return '\n'.join(insert_statements)

    # Regex to find COPY blocks: COPY table (cols) FROM stdin; ... \.
    # Note: Use [^\\] to ensure we don't skip over a block
    pattern = r'COPY (public\.\w+) \((.*?)\) FROM stdin;\n(.*?)\n\\\.'
    
    # Find all matches
    all_inserts = []
    for match in re.finditer(pattern, content, flags=re.DOTALL):
        # Double check if we accidentally skipped a block by checking if \. is inside data
        table_name = match.group(1)
        columns = match.group(2).replace('current_path', 'shipment_path')
        data = match.group(3).strip()
        
        # If data contains "COPY ", it means we overshot an empty table
        if "COPY " in data:
            # Split and take only the first part before the first \.
            # But the regex already overshot. Let's fix the regex to be safer.
            continue 

    # Better approach: split by COPY and process
    sections = re.split(r'COPY ', content)
    all_inserts = []
    for section in sections[1:]: # Skip first part before first COPY
        # Parse: public.table (cols) FROM stdin; data \.
        match = re.search(r'(public\.\w+) \((.*?)\) FROM stdin;\n(.*?)\n\\\.', "COPY " + section, flags=re.DOTALL)
        if match:
            table_name = match.group(1)
            columns_str = match.group(2)
            
            # Map columns
            columns_list = [c.strip() for c in columns_str.split(',')]
            
            # FIX: Skip 'name' in users table
            if table_name == 'public.users' and 'name' in columns_list:
                # Find the index of 'name' to skip its data later
                name_index = columns_list.index('name')
                columns_list.pop(name_index)
            else:
                name_index = -1
                
            # FIX: Map current_path to shipment_path
            columns_list = [c.replace('current_path', 'shipment_path') for c in columns_list]
            
            columns = ", ".join(columns_list)
            data = match.group(3).strip()
            
            if not data or data == '\\.':
                continue
                
            # Process rows...
            rows = data.split('\n')
            values = []
            for row in rows:
                if row.strip() == '\\.': continue
                fields = row.split('\t')
                
                # Skip the 'name' field data if it was in users
                if name_index != -1:
                    fields.pop(name_index)
                    
                processed_fields = []
                for field in fields:
                    if field == '\\N': processed_fields.append('NULL')
                    elif field.lower() == 't': processed_fields.append('true')
                    elif field.lower() == 'f': processed_fields.append('false')
                    elif field.replace('.','',1).isdigit() or (field.startswith('-') and field[1:].replace('.','',1).isdigit()):
                        processed_fields.append(field)
                    else:
                        processed_fields.append("'" + field.replace("'", "''") + "'")
                values.append(f"({', '.join(processed_fields)})")
            
            if values:
                all_inserts.append(f"INSERT INTO {table_name} ({columns}) VALUES\n{',\n'.join(values)}\nON CONFLICT DO NOTHING;")

    final_sql = "\n\n".join(all_inserts)

    footer = """
SET session_replication_role = 'origin';
SELECT setval('users_id_seq', (SELECT MAX(id) FROM users));
SELECT setval('warehouse_id_seq', (SELECT MAX(id) FROM warehouse));
SELECT setval('transit_node_id_seq', (SELECT MAX(id) FROM transit_node));
SELECT setval('driver_location_id_seq', (SELECT MAX(id) FROM driver_location));
SELECT setval('routes_id_seq', (SELECT MAX(id) FROM routes));
"""

    header = """-- FULL CLEAN RESTORE
SET session_replication_role = 'replica';
TRUNCATE TABLE alert, route_option, shipment, driver_location, routes, transport, transit_node, warehouse, users RESTART IDENTITY CASCADE;
"""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(header + final_sql + footer)

if __name__ == "__main__":
    convert_copy_to_insert(
        r'c:\Users\royar\Videos\FINAL SCM\SupplyLens\db-backup\supply_chain_db_backup_final.sql',
        r'c:\Users\royar\Videos\FINAL SCM\SupplyLens\full_restore.sql'
    )
