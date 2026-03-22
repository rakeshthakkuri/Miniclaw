---
name: read_excel
description: Read an Excel file and return its contents as structured data (headers + rows).
parameters:
  - name: file_path
    type: string
    description: Path to the .xlsx or .xls file to read
    required: true
  - name: max_rows
    type: integer
    description: Maximum number of rows to read (default 50)
    required: false
---

# Instructions
When you need to examine the contents of an Excel file:
1. Call read_excel with the file path
2. The tool returns headers and row data
3. Note the total row count and column names for context
4. Use the returned data to answer the user's question directly
