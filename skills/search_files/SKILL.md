---
name: search_files
description: Search for a keyword or pattern across all files in a directory, returning matching filenames and lines.
parameters:
  - name: folder_path
    type: string
    description: Path to the folder to search within
    required: true
  - name: query
    type: string
    description: Text or pattern to search for (case-insensitive substring match)
    required: true
  - name: file_types
    type: string
    description: Comma-separated list of file extensions to search (e.g., "xlsx,csv"). Default searches all supported types.
    required: false
---

# Instructions
When the user wants to find specific data across multiple files:
1. Call search_files with the folder path and query term
2. The tool reads supported files (.xlsx, .csv, .txt) and checks every cell/line for the query
3. Present results grouped by file: which files matched, which rows, and the matching content
4. If no matches are found, say so clearly and suggest alternative search terms

Note: This tool performs a brute-force full scan of every cell/line — best suited for small directories. For large file sets, prefer narrowing with list_folder first.
