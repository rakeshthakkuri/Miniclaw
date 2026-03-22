---
name: list_folder
description: List all files in a specified directory, showing file names, sizes, and types.
parameters:
  - name: folder_path
    type: string
    description: Absolute or relative path to the folder to list
    required: true
---

# Instructions
When the user asks to "open a folder", "show files in", "list directory", or similar:
1. Call the list_folder tool with the provided path
2. Present the results as a clean list showing filename, size, and type
3. If Excel files (.xlsx, .xls) are found, mention them specifically
4. If no files are found, say the folder is empty
