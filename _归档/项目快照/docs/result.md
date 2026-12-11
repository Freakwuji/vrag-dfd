# result

## nosvd-norag-llm

```bash
D:\VRAG&LLM-DFD>python run.py evaluate --input output/llm_output_norag.jsonl
Frame-level AUC : 0.5228211805555555
Video-level AUC : 0.5121875
Accuracy        : 0.5223529411764706
Valid samples   : 425
  FAKE: acc=0.10849056603773585 (23/212)
  REAL: acc=0.9342723004694836 (199/213)
```

## nosvd-rag-llm

```bash
D:\VRAG&LLM-DFD>python run.py evaluate
Frame-level AUC : 0.5447048611111112
Video-level AUC : 0.4859375
Accuracy        : 0.5485961123110151
Valid samples   : 463
  FAKE: acc=0.17094017094017094 (40/234)
  REAL: acc=0.9344978165938864 (214/229)
```

