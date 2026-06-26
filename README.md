# ABSA for Thailand Hotel Reviews

Aspect-Based Sentiment Analysis on 586K Agoda reviews → 2.4M atomized segments.

## Results
- **Aspect Classification:** F1 = 0.97 (MiniLM + LogReg)
- **Sentiment Classification:** F1 = 0.89 (MiniLM + LogReg)

## Pipeline Flow

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           PIPELINE FLOW                                  │
└─────────────────────────────────────────────────────────────────────────┘

[1] SCRAPE                    [2] ATOMIZE                  [3] LABEL (manual)
    │                             │                             │
    ▼                             ▼                             ▼
┌─────────┐                 ┌───────────┐                 ┌───────────┐
│ Agoda   │  586K reviews   │ Split by  │  2.4M segments  │ Hand-label│
│ Hotels  │ ──────────────► │ sentence  │ ──────────────► │ 1,092     │
│ 4 cities│                 │ + clause  │                 │ samples   │
└─────────┘                 └───────────┘                 └───────────┘
    │                             │                             │
    │ scraper/                    │ preprocessing/              │ data/
    │ scrape_reviews.py           │ atomize.py                  │ gold_standard.csv
    │                             │                             │
    └─────────────────────────────┴─────────────────────────────┘
                                  │
                                  ▼
                    [4] TRAIN & COMPARE MODELS
                              │
                              ▼
                    ┌───────────────────┐
                    │ 5 models tested:  │
                    │ • MiniLM + LogReg │ ◄── Winner (F1: 0.97/0.89)
                    │ • mBERT           │
                    │ • DistilBERT      │
                    │ • XLM-RoBERTa     │
                    │ • Gemini          │
                    └───────────────────┘
                              │
                              │ training/train_models.py
                              ▼
                    [5] INFERENCE (full dataset)
                              │
                              ▼
                    ┌───────────────────┐
                    │ Label 2.4M        │
                    │ segments with     │
                    │ aspect + sentiment│
                    └───────────────────┘
                              │
                              │ inference/predict.py
                              ▼
                    [6] ANALYSIS
                              │
                              ▼
                    ┌───────────────────────────────────────┐
                    │ Q1: Japan vs China cleanliness? → No  │
                    │ Q2: Japan vs China bathroom? → Yes 2x │
                    │ Q3: First vs last sentence? → First   │
                    │ Q4: Stay duration vs detail? → No     │
                    └───────────────────────────────────────┘
                              │
                              │ analysis/hypothesis_testing.py
                              ▼
                    [7] VISUALIZATIONS
                              │
                              ▼
                        visualizations/*.png
```

## Folder Structure

```
Magic_Senior_Proj/
├── README.md
├── requirements.txt
├── scraper/
│   ├── discover_hotels.py    # Find hotel URLs
│   ├── scrape_reviews.py     # Scrape reviews
│   ├── config.py             # Settings
│   └── utils.py              # Helpers
├── preprocessing/
│   └── atomize.py            # Split reviews → sentences
├── training/
│   ├── train_models.py       # Compare 5 models
│   └── ABSA_Model_Comparison.ipynb
├── inference/
│   └── predict.py            # Apply model to full dataset
├── analysis/
│   └── hypothesis_testing.py # Q1-Q4 statistical tests
├── data/
│   └── gold_standard.csv     # 1,092 labeled samples
└── visualizations/
    └── *.png                 # Charts for poster
```

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# 1. Scrape (optional - data already collected)
cd scraper && python scrape_reviews.py

# 2. Atomize
python preprocessing/atomize.py

# 3. Train & compare models
python training/train_models.py

# 4. Predict on full dataset
python inference/predict.py

# 5. Run hypothesis tests
python analysis/hypothesis_testing.py
```

## Key Findings

| Question | Result | p-value |
|----------|--------|---------|
| Q1: Japanese care more about cleanliness? | No | 0.4517 |
| Q2: Japanese care more about bathrooms? | Yes (2x) | <0.001 |
| Q3: First or last sentence matters more? | First (Primacy) | <0.001 |
| Q4: Longer stay = more detailed review? | No | r=0.064 |

## Models Compared

| Model | Aspect F1 | Sentiment F1 |
|-------|-----------|--------------|
| **MiniLM + LogReg** | **0.97** | **0.89** |
| mBERT | 0.97 | 0.79 |
| DistilBERT | 0.89 | 0.83 |
| XLM-RoBERTa | 0.92 | 0.81 |
| Gemini (zero-shot) | 0.60 | 0.55 |

## Data

- **Full dataset:** 586K reviews → 2.4M segments (not included, too large)
- **Gold standard:** 1,092 manually labeled samples (included)
- **8 Aspects:** Room, Location, Service, Value, Facilities, Food, Cleanliness, Bathroom
- **3 Sentiments:** Positive, Neutral, Negative
