# VisuForge blind audit — instructions for reviewers

Thank you for helping. You will answer 40 questions about synthetic process-flow diagrams, using ONLY the image.

1. Work alone. Do not discuss items with other reviewers until everyone has submitted.
2. Open `images/<audit_id>.png` for each row of `audit_sheet.csv` (rows are in random order).
3. Read the legend at the bottom of each image. The rules are:
   - Solid lines are pipes; the arrowhead shows the only direction material can flow.
   - A filled dot joins pipes. Pipes that cross WITHOUT a dot are NOT connected.
   - A closed valve (solid bow-tie) or a stopped pump (circle with an X) blocks flow; open valves (outlined bow-tie),
     running pumps (circle with a triangle), tanks and dots let flow pass.
   - Dashed lines are signal lines, not pipes.
4. Write your answer in `auditor_answer` using the requested format (yes/no, an integer, a label such as XV-123,
   or a comma-separated list of labels, or `none`).
5. Rate `confidence_1to3` (1 = guessing, 3 = certain). Use `notes` for anything ambiguous or unreadable in the
   image — these notes are the most valuable part of the audit.
6. Record the minutes you spent in total at the top of your email; do not use any AI tool or software help.
7. Return the file renamed `audit_sheet_<your-initials>.csv`.

You will not be shown the reference answers until all reviewers have submitted.
