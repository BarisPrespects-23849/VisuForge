# VisuForge blind audit, packet v2 — instructions for reviewers

Thank you for helping. You will answer 40 questions about synthetic process-flow diagrams, using ONLY the
images in this packet. The packet holds three things: this file, `audit_sheet.csv` and the folder `images/`.
It contains no answers.

## Before you start: keep the audit blind

The diagrams are produced by public code, and some project material shows answers. Until you have returned your
sheet, do NOT:

- open the VisuForge repository, its website or code-hosting page, its `examples/`, `docs/`, figures, paper,
  slides or dashboard;
- run any VisuForge code, or any program that analyses the images;
- use an AI assistant or chatbot in any way, or ask another person.

An ordinary image viewer with zoom is fine. If you have already seen VisuForge material, say so in your email
(what, roughly); your answers are still useful and will be reported separately.

## How to answer

1. Work alone. Do not discuss items with other reviewers until everyone has submitted.
2. For each row of `audit_sheet.csv` (rows are in random order), open the image named in the `image` column,
   e.g. `images/A01.png`, and read the `question` and `answer_format`.
3. Each image has a legend at the bottom. These are the rules, word for word the same text an AI model
   receives with every question:

   > You answer questions about a simplified process-flow diagram. Read the diagram using these rules:
   >
   > Components
   > - Tank: rounded rectangle labelled TK-###. Tanks always let material pass.
   > - Valve: bow-tie shape (two triangles meeting at a point) labelled XV-###. An OUTLINED (hollow) valve is OPEN and lets material pass. A SOLID (filled) valve is CLOSED and blocks flow.
   > - Pump: circle labelled P-###. A filled triangle inside means RUNNING (passes flow). An X inside means STOPPED (blocks flow).
   > - Junction: a small filled dot. It connects every pipe that ends at it.
   > - Instruments (circles tagged PI/FI/LI/TI-###) and dashed lines are signal lines, not pipes. They never carry flow.
   >
   > Rules
   > 1. A solid line is a pipe. Its single arrowhead gives the flow direction; material only moves in the arrow direction.
   > 2. A closed valve or stopped pump can still be reached, but material does not continue past it. Tanks and junctions always pass material.
   > 3. Material can flow from A to B only if there is a path following the arrows from A to B on which every component before B passes flow.
   > 4. A junction dot connects the pipes that meet at it (direction still applies to each pipe).
   > 5. Two pipes that cross WITHOUT a dot are NOT connected.
   > 6. Parts of the diagram that are not joined by pipes exchange no material. Ignore pressure, capacity, gravity and timing.
   > Label numbers are arbitrary and say nothing about order or layout.

4. Write your answer in `auditor_answer` in the requested format: `yes`/`no`, an integer, one label such as
   `XV-123`, a comma-separated list of labels such as `TK-101, TK-202`, or `none` for an empty list.
5. Rate `confidence_1to3` (1 = guessing, 2 = fairly sure, 3 = certain). Use `notes` for anything ambiguous or hard
   to read in the image or the question. These notes are the most valuable part of the audit.
6. Do not change the `audit_id`, `image`, `question` or `answer_format` columns, and do not add, remove or
   reorder rows.

## Time

Expect roughly 1 to 2 hours for all 40 items (a planning estimate, not a measurement: about 1.5 to 3 minutes per
item; the larger diagrams take longer). You may split the work into several sessions. Keep a note of the total
minutes you spent.

## Returning the sheet

1. Save the sheet as CSV (UTF-8). If you edit it in a spreadsheet program, use "Save as CSV", not .xlsx.
2. Rename it `audit_sheet_v2_<your-initials>.csv` (for example `audit_sheet_v2_AB.csv`).
3. Reply to the email that brought you this packet, attach the file, and write in the email body:
   - the total minutes you spent;
   - whether you have worked with P&IDs or process-flow diagrams before (yes/no);
   - whether you had seen any VisuForge material before or during the audit (yes/no; if yes, what).
   Your name is not needed in the sheet.

You will not be shown the reference answers until all reviewers have submitted.
