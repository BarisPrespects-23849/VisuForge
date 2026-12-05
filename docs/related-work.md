# Related work and what VisuForge adds

Status 2026-12-04. Every statement about another benchmark below was checked against its primary source (arXiv
abstract or full text, or the publisher record) on 2026-12-04. A later re-check (final judge review,
`docs/audit/final-judge-review-2026-12-04.md`) confirmed [10], [11] and [13]; the publisher page for [14] (PIDQA)
returned HTTP 403 on that re-check, so [14] rests on the first check only. Flowchart QA work such as FlowVQA is not
discussed here (a known gap). Where a page did not state something (a venue, a
construction detail), we do not state it either. This is a targeted comparison, not a systematic review: we
searched for the benchmarks named in the brief plus P&ID, circuit and graph-reading work, and we do **not** claim
that VisuForge is the first to do any single thing. Several of its ingredients have clear precedents, listed below.

## The differentiation thesis

Existing visual-question benchmarks mostly take their answers from human annotation, from a source table, or from
a program run on the generator's own scene description, and they score plain accuracy. VisuForge instead derives
every reference answer twice from **different inputs** (the logical scene, and a graph rebuilt from the rendered
SVG geometry alone) plus a third, cross-language implementation, so a reference is accepted only if it holds for
what was actually drawn. It then builds the test so that each named misreading (crossing read as a joint, pipes
read in both directions, valve or pump state ignored) produces a **specific wrong answer** on one question and not on a matched
question about the same image, pairs images that differ in **one localised drawn element**, and fixes the
confirmatory analysis in a **pre-registration** frozen by hash before any test request.

## Comparison table

| Benchmark | Images | Where answers come from | Paired / contrastive items | Construction relevant to VisuForge |
|---|---|---|---|---|
| AI2D [1] | >5,000 real grade-school science diagrams | human annotation of constituents and relations; 15,000 QA | no | diagram QA, but natural diagrams with human-made ground truth |
| FigureQA [2] | synthetic scientific-style plots (5 types) | the numerical data used to generate each figure; 15 templates | no | procedural generation with templated questions and answers from generator data; bounding boxes for plot elements |
| PlotQA [3] | 224,377 plots built from real-world data | crowd-sourced templates over the source data; 28.9M QA | no | template QA over plots; answers often outside a fixed vocabulary |
| ChartQA [4] | real charts crawled from Statista, Pew Research, Our World in Data, OECD | 9.6K human-written questions + 23.1K generated from chart summaries | no | real charts, human and generated questions |
| CharXiv [5] | 2,323 charts from arXiv papers | descriptive and reasoning questions handpicked, curated and verified by human experts | no | realistic charts, expert-verified answers |
| MathVista [6] | 6,141 examples from 28 existing datasets + 3 new (IQTest, FunctionQA, PaperQA) | inherited from source datasets / new annotation | no | aggregate benchmark for math in visual contexts |
| VisualPuzzles [7] | puzzles in five reasoning categories | many questions manually translated from the Chinese Civil Service Examination | no | decouples reasoning from domain knowledge |
| CLEVR [8] | rendered 3D scenes (Blender) from sampled scene graphs | a functional program executed on the scene graph; rejection sampling balances answers | no | closest methodological precedent: procedural images with programmatic ground truth and controlled bias |
| BlindTest ("VLMs are blind") [9] | 7 simple synthetic tasks (e.g. how many times two lines intersect, overlapping circles) | known by construction | no | shows models fail at low-level geometry such as line intersections |
| VisionGraph [10] | graphs from NLGraph rendered with NetworkX | graph algorithms; 8 tasks from connectivity to shortest path | no | graph reasoning on images of abstract node-link graphs |
| "VLMs have Tunnel Vision" [11] | three procedural generators, incl. breadboard circuits whose wires cross | known by construction | no | procedurally generated wire diagrams with crossings; tests contour tracing |
| Digitize-PID [12] | synthetic Dataset-P&ID, 500 P&IDs with noise | annotations for symbols, pipes, text | no | synthetic P&IDs for digitisation, not VQA of a frontier model |
| P&ID graph digitisation [13] | real-world P&IDs with graph-level ground truth | manual annotation | no | P&ID → graph extraction benchmark |
| PIDQA [14] | P&ID sheets | answers from an entity graph recovered from the image, queried via LLM-generated Cypher; 64,000 QA | no | P&ID QA through a recovered graph, not direct image reading |

Pairing and contrast precedents (not diagram benchmarks): VQA v2 pairs each question with a similar image that
has a different answer, so language priors alone fail [15]; NaturalBench matches each question with two images
with different answers [16]; contrast sets alter test instances in small, meaningful ways, usually flipping the
label, to probe a model's local decision boundary [17]. Pre-registration, separating confirmatory from
exploratory analysis by fixing questions and analysis before outcomes are seen, is argued for in [18].

## Five distinctions, stated precisely

1. **Procedural generation with formal semantics.** Procedural generation itself is not new (FigureQA [2],
   CLEVR [8], BlindTest [9], Tunnel Vision [11], Digitize-PID [12]). What VisuForge adds for this domain is a
   written, versioned semantics (`docs/semantics.md`, rules R1–R8) that turns every image into a directed
   reachability problem with blocking components, plus drawing rules that make the decisive cue unambiguous by
   construction and are re-checked on the output (crossings perpendicular, ≥ 18 px from bends, ≥ 30 px from any
   dot; no T-contact without a dot; no collinear near-miss). CLEVR's answers come from executing a program on the
   scene graph [8]; VisuForge's Solver A does the same, but that is only half of its verification.
2. **Ground truth verified by reconstruction from the drawing** (independent in code and input, not in semantics). In the benchmarks above, answers come from the
   generator's own data or scene description [2, 8], from source data [3], or from human annotation and expert
   verification [1, 4, 5]. None of the papers we read describes re-deriving each answer from the rendered
   artefact with code that cannot see the generator. VisuForge's Solver B reads only the emitted SVG geometry
   (shapes, fills, dots, arrowheads, line endpoints), uses different algorithms, and is forbidden by a test from
   importing the generator, scene model, renderer or Solver A (ADR-002). A task is kept only if the two agree:
   498/498 on the benchmark, with a Rust re-implementation also 498/498 and a 21-fault injection matrix all
   detected. The limit is stated in `docs/limitations.md`: the three engines share one structural input
   (scene/SVG), and none reads the PNG, which is covered only by pixel probes; a reversed arrowhead, a missing
   pipe or swapped labels injected into the PNG alone pass every validator (judge audit M3).
3. **Counterfactual, pixel-localised pairs.** VQA v2 [15], NaturalBench [16] and contrast sets [17] pair items whose
   answers differ, using natural or hand-edited data. VisuForge's sensitivity pairs apply one semantic mutation to
   a frozen scene (toggle a gate, reverse a pipe, remove a pipe) with arrowheads frozen, and a pair is accepted
   only if the bounding box of changed pixels lies inside the mutated element's expected region; invariance pairs
   re-lay out or re-colour the same plant so the answer must not change (Fig. 4). The localisation check is a
   bounding box, not a mask (audit F4, open).
4. **Trap tags that require a specific wrong answer, tested within the same image.** Each question is re-solved
   under three misreading operators. A task is a trap for operator M only if M yields a *different, well-defined*
   answer (ADR-008); a misreading that only makes the question ill-posed does not count. The confirmatory test
   compares 37 within-scene groups where trap and control share scene, image, level and family and their tag sets
   differ by exactly one operator. This is close in spirit to BlindTest's and Tunnel Vision's diagnosis of
   perceptual failure [9, 11], but it names the misreading and predicts the exact wrong answer it would cause, so
   wrong answers can be attributed (exploratorily) to an operator. One limit, found by audit: in the frozen
   benchmark 97.6% of pipes run west to east, so an arrow-blind reader that assumes left-to-right flow passes all
   11 `ignore_direction` groups. Those groups test bidirectional reading, not arrow reading (methodology §11b.3);
   arrow reading is tested only by the supplementary Directional Shortcut Challenge (`docs/challenge-direction.md`).
5. **Pre-registration.** The hypotheses H1–H4, their estimands, tests, minimum-sample conditions and Holm
   correction were written and hash-frozen per model before any test-split request (`docs/methodology.md` §3,
   §11–12), following the logic of [18]. We did not find a pre-registered confirmatory analysis in the benchmark
   papers listed above; we did not search the literature exhaustively for one.

## What VisuForge does not claim

- It is not the first synthetic P&ID dataset [12], nor the first P&ID QA dataset [14], nor the first
  procedurally generated test of line crossings or wire tracing [9, 11].
- It does not measure reading of real P&IDs: the drawings are clean, simplified and carry a legend
  (`docs/problem.md`, "Scope limits").
- It does not show that a model reads arrowheads: the frozen benchmark's left-to-right layout lets an arrow-blind
  reader pass its direction items (`docs/technical-report.md` §4a). The challenge set built for this has no model
  results yet.
- It has no model results at the time of writing; see `docs/results-template.md`.

## References (verified 2026-12-04)

1. A. Kembhavi, M. Salvato, E. Kolve, M. Seo, H. Hajishirzi, A. Farhadi. *A Diagram Is Worth A Dozen Images*
   (the AI2D dataset).
   arXiv:1603.07396, 2016. https://arxiv.org/abs/1603.07396
2. S. E. Kahou, V. Michalski, A. Atkinson, A. Kadar, A. Trischler, Y. Bengio. *FigureQA: An Annotated Figure
   Dataset for Visual Reasoning.* ICLR 2018 workshop; arXiv:1710.07300. https://arxiv.org/abs/1710.07300
3. N. Methani, P. Ganguly, M. M. Khapra, P. Kumar. *PlotQA: Reasoning over Scientific Plots.* WACV 2020;
   arXiv:1909.00997. https://arxiv.org/abs/1909.00997
4. A. Masry, D. X. Long, J. Q. Tan, S. Joty, E. Hoque. *ChartQA: A Benchmark for Question Answering about Charts
   with Visual and Logical Reasoning.* Findings of ACL 2022; arXiv:2203.10244. https://arxiv.org/abs/2203.10244
5. Z. Wang, M. Xia, L. He, H. Chen, Y. Liu, R. Zhu, K. Liang, X. Wu, H. Liu, S. Malladi, A. Chevalier, S. Arora,
   D. Chen. *CharXiv: Charting Gaps in Realistic Chart Understanding in Multimodal LLMs.* arXiv:2406.18521, 2024.
   https://arxiv.org/abs/2406.18521
6. P. Lu, H. Bansal, T. Xia, J. Liu, C. Li, H. Hajishirzi, H. Cheng, K.-W. Chang, M. Galley, J. Gao. *MathVista:
   Evaluating Mathematical Reasoning of Foundation Models in Visual Contexts.* ICLR 2024; arXiv:2310.02255.
   https://arxiv.org/abs/2310.02255
7. Y. Song, T. Ou, Y. Kong, Z. Li, G. Neubig, X. Yue. *VisualPuzzles: Decoupling Multimodal Reasoning Evaluation
   from Domain Knowledge.* arXiv:2504.10342, 2025. https://arxiv.org/abs/2504.10342
8. J. Johnson, B. Hariharan, L. van der Maaten, L. Fei-Fei, C. L. Zitnick, R. Girshick. *CLEVR: A Diagnostic
   Dataset for Compositional Language and Elementary Visual Reasoning.* arXiv:1612.06890, 2016.
   https://arxiv.org/abs/1612.06890
9. P. Rahmanzadehgervi, L. Bolton, M. R. Taesiri, A. T. Nguyen. *Vision language models are blind: Failing to
   translate detailed visual features into words.* arXiv:2407.06581, 2024. https://arxiv.org/abs/2407.06581
10. Y. Li, B. Hu, H. Shi, W. Wang, L. Wang, M. Zhang. *VisionGraph: Leveraging Large Multimodal Models for Graph
    Theory Problems in Visual Context.* ICML 2024; arXiv:2405.04950. https://arxiv.org/abs/2405.04950
11. S. Berman, J. Deng. *VLMs have Tunnel Vision: Evaluating Nonlocal Visual Reasoning in Leading VLMs.*
    NeurIPS 2025; arXiv:2507.13361. https://arxiv.org/abs/2507.13361
12. S. Paliwal, A. Jain, M. Sharma, L. Vig. *Digitize-PID: Automatic Digitization of Piping and Instrumentation
    Diagrams.* PAKDD 2021 (Trends and Applications in Knowledge Discovery and Data Mining, pp. 168–180);
    arXiv:2109.03794. https://arxiv.org/abs/2109.03794
13. J. M. Stürmer, M. Graumann, T. Koch. *From Engineering Diagrams to Graphs: Digitizing P&IDs with
    Transformers.* IEEE DSAA 2025; arXiv:2411.13929. https://arxiv.org/abs/2411.13929
14. M. Gupta, C. Wei, T. Czerniawski, R. Eiris. *PIDQA: Question Answering on Piping and Instrumentation
    Diagrams.* Machine Learning and Knowledge Extraction 7(2):39, 2025. https://doi.org/10.3390/make7020039
15. Y. Goyal, T. Khot, D. Summers-Stay, D. Batra, D. Parikh. *Making the V in VQA Matter: Elevating the Role of
    Image Understanding in Visual Question Answering.* arXiv:1612.00837, 2016. https://arxiv.org/abs/1612.00837
16. B. Li, Z. Lin, W. Peng, J. de D. Nyandwi, D. Jiang, Z. Ma, S. Khanuja, R. Krishna, G. Neubig, D. Ramanan.
    *NaturalBench: Evaluating Vision-Language Models on Natural Adversarial Samples.* NeurIPS 2024;
    arXiv:2410.14669. https://arxiv.org/abs/2410.14669
17. M. Gardner, Y. Artzi, V. Basmova, J. Berant, B. Bogin, et al. *Evaluating Models' Local Decision Boundaries
    via Contrast Sets.* arXiv:2004.02709, 2020. https://arxiv.org/abs/2004.02709
18. B. A. Nosek, C. R. Ebersole, A. C. DeHaven, D. T. Mellor. *The preregistration revolution.* PNAS
    115(11):2600–2606, 2018. https://doi.org/10.1073/pnas.1708274114
