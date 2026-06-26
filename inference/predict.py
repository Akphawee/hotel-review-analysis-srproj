#!/usr/bin/env python3
"""Apply best models (LaBSE+LogReg for aspect, MiniLM+SVM for sentiment) to full dataset."""

import pandas as pd
import os
import time
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler
from tqdm import tqdm
import warnings
warnings.filterwarnings('ignore')

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD_PATH = os.path.join(PROJECT_ROOT, "data", "gold_standard.csv")
FULL_PATH = os.path.join(PROJECT_ROOT, "data", "atomized_reviews.csv")
OUTPUT_PATH = os.path.join(PROJECT_ROOT, "data", "labeled_reviews.csv")

MINORITY_CLASSES = ['bathroom', 'food', 'cleanliness', 'value']
TARGET_COUNT = 180


def back_translate(text, translators):
    en_fr_tok, en_fr_model, fr_en_tok, fr_en_model = translators
    try:
        text = str(text)[:500]
        inputs = en_fr_tok(text, return_tensors="pt", padding=True, truncation=True, max_length=512)
        fr = en_fr_tok.decode(en_fr_model.generate(**inputs, max_length=512)[0], skip_special_tokens=True)
        inputs = fr_en_tok(fr, return_tensors="pt", padding=True, truncation=True, max_length=512)
        return fr_en_tok.decode(fr_en_model.generate(**inputs, max_length=512)[0], skip_special_tokens=True)
    except:
        return text


def augment(train_df, translators):
    rows = []
    for cls in MINORITY_CLASSES:
        data = train_df[train_df['aspect'] == cls]
        needed = TARGET_COUNT - len(data)
        if needed <= 0:
            continue
        print(f"  {cls}: {len(data)} -> {TARGET_COUNT}")
        for _, row in tqdm(data.sample(n=needed, replace=True, random_state=42).iterrows(), total=needed, desc=f"  {cls}"):
            new = back_translate(row['review_text'], translators)
            if new != row['review_text'] and len(new) > 10:
                rows.append({'review_text': new, 'aspect': row['aspect'], 'label': row['label']})
    return pd.DataFrame(rows)


def main():
    start = time.time()

    print("Loading data...")
    gold = pd.read_csv(GOLD_PATH)
    gold = gold[['review_text', 'aspect', 'label']].dropna()
    gold['review_text'] = gold['review_text'].astype(str)

    full = pd.read_csv(FULL_PATH)
    full['review_text'] = full['review_text'].fillna('').astype(str)
    print(f"Gold: {len(gold)}, Full: {len(full):,}")

    train_df, _ = train_test_split(gold, test_size=0.2, random_state=42)

    print("\nAugmenting minority classes...")
    from transformers import MarianMTModel, MarianTokenizer
    translators = (
        MarianTokenizer.from_pretrained("Helsinki-NLP/opus-mt-en-fr"),
        MarianMTModel.from_pretrained("Helsinki-NLP/opus-mt-en-fr"),
        MarianTokenizer.from_pretrained("Helsinki-NLP/opus-mt-fr-en"),
        MarianMTModel.from_pretrained("Helsinki-NLP/opus-mt-fr-en"),
    )
    augmented = augment(train_df, translators)
    train_aug = pd.concat([train_df, augmented], ignore_index=True)
    print(f"Train: {len(train_df)} -> {len(train_aug)}")

    print("\nLoading embedders...")
    from sentence_transformers import SentenceTransformer
    labse = SentenceTransformer("sentence-transformers/LaBSE")
    minilm = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

    print("\nTraining aspect (LaBSE + LogReg C=2)...")
    X = labse.encode(gold['review_text'].tolist(), show_progress_bar=True, batch_size=32)
    clf_asp = LogisticRegression(C=2.0, class_weight='balanced', max_iter=1000)
    clf_asp.fit(X, gold['aspect'].tolist())

    print("Training sentiment (MiniLM + SVM)...")
    X = minilm.encode(train_aug['review_text'].tolist(), show_progress_bar=True, batch_size=32)
    scaler = StandardScaler()
    X = scaler.fit_transform(X)
    clf_sent = SVC(C=1.0, kernel='rbf', class_weight='balanced')
    clf_sent.fit(X, train_aug['label'].tolist())

    print("\nPredicting...")
    texts = full['review_text'].tolist()
    asp_preds, sent_preds = [], []

    for i in tqdm(range(0, len(texts), 5000)):
        batch = texts[i:i+5000]
        asp_preds.extend(clf_asp.predict(labse.encode(batch, show_progress_bar=False, batch_size=64)))
        emb = minilm.encode(batch, show_progress_bar=False, batch_size=64)
        sent_preds.extend(clf_sent.predict(scaler.transform(emb)))

    full['predicted_aspect'] = asp_preds
    full['predicted_sentiment'] = sent_preds
    full.to_csv(OUTPUT_PATH, index=False)

    print(f"\nDone in {(time.time()-start)/60:.1f}min -> {OUTPUT_PATH}")
    print(full['predicted_aspect'].value_counts())
    print(full['predicted_sentiment'].value_counts())


if __name__ == "__main__":
    main()
