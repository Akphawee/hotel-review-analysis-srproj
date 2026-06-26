#!/usr/bin/env python3
"""Split reviews into sentences and predict aspect/sentiment for each."""

import pandas as pd
import re
import time
import os
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler
from tqdm import tqdm
import warnings
warnings.filterwarnings('ignore')

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD_PATH = os.path.join(PROJECT_ROOT, "data", "gold_standard.csv")
FULL_PATH = os.path.join(PROJECT_ROOT, "data", "reviews.csv")
OUTPUT_PATH = os.path.join(PROJECT_ROOT, "data", "atomized_reviews.csv")


def split_sentences(text):
    if pd.isna(text) or not isinstance(text, str) or len(text.strip()) == 0:
        return []

    text = str(text).strip()
    sentences = re.split(r'(?<=[.!?])\s+|(?<=[.!?])(?=[A-Z])|(?<=\.{3})\s+', text)

    result = []
    for sent in sentences:
        for part in sent.split('\n'):
            part = part.strip()
            words = part.split()
            if len(words) >= 3 and len(part) >= 10 and re.search(r'[a-zA-Z]', part):
                result.append(part)

    return result if result else [text]


def main():
    start = time.time()

    print("Loading data...")
    gold_df = pd.read_csv(GOLD_PATH)
    gold_df = gold_df[['review_text', 'aspect', 'label']].dropna()
    gold_df['review_text'] = gold_df['review_text'].astype(str)

    full_df = pd.read_csv(FULL_PATH)
    full_df['review_text'] = full_df['review_text'].fillna('').astype(str)
    print(f"Gold: {len(gold_df)}, Full: {len(full_df):,}")

    print("Loading models...")
    from sentence_transformers import SentenceTransformer
    labse = SentenceTransformer("sentence-transformers/LaBSE")
    minilm = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

    print("Training classifiers...")
    X_gold = gold_df['review_text'].tolist()

    X_labse = labse.encode(X_gold, show_progress_bar=True, batch_size=32)
    clf_aspect = LogisticRegression(C=2.0, class_weight='balanced', max_iter=1000)
    clf_aspect.fit(X_labse, gold_df['aspect'].tolist())

    X_minilm = minilm.encode(X_gold, show_progress_bar=True, batch_size=32)
    scaler = StandardScaler()
    X_minilm_scaled = scaler.fit_transform(X_minilm)
    clf_sentiment = SVC(C=1.0, kernel='rbf', class_weight='balanced')
    clf_sentiment.fit(X_minilm_scaled, gold_df['label'].tolist())

    print("Atomizing reviews...")
    rows = []
    for idx, row in tqdm(full_df.iterrows(), total=len(full_df)):
        review_id = row.get('review_id', idx)
        sentences = split_sentences(row['review_text'])

        for sent_idx, sent in enumerate(sentences):
            rows.append({
                'review_id': review_id,
                'property_id': row.get('property_id'),
                'sentence_index': sent_idx,
                'sentence_text': sent,
                'rating_score': row.get('rating_score'),
                'reviewer_nationality': row.get('reviewer_nationality'),
                'stay_duration': row.get('stay_duration'),
                'original_review': row['review_text'][:500]
            })

    atomized = pd.DataFrame(rows)
    print(f"Sentences: {len(atomized):,} ({len(atomized)/len(full_df):.1f}x expansion)")

    print("Predicting...")
    sentences = atomized['sentence_text'].tolist()
    aspect_preds, sentiment_preds = [], []

    for i in tqdm(range(0, len(sentences), 5000)):
        batch = sentences[i:i+5000]

        emb = labse.encode(batch, show_progress_bar=False, batch_size=64)
        aspect_preds.extend(clf_aspect.predict(emb))

        emb = minilm.encode(batch, show_progress_bar=False, batch_size=64)
        sentiment_preds.extend(clf_sentiment.predict(scaler.transform(emb)))

    atomized['predicted_aspect'] = aspect_preds
    atomized['predicted_sentiment'] = sentiment_preds
    atomized.to_csv(OUTPUT_PATH, index=False)

    print(f"\nDone in {(time.time()-start)/60:.1f}min -> {OUTPUT_PATH}")
    print(atomized['predicted_aspect'].value_counts())
    print(atomized['predicted_sentiment'].value_counts())


if __name__ == "__main__":
    main()
