#!/usr/bin/env python3
"""Compare different models for aspect and sentiment classification."""

import pandas as pd
import numpy as np
import os
import time
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from tqdm import tqdm
import warnings
warnings.filterwarnings('ignore')

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD_PATH = os.path.join(PROJECT_ROOT, "data", "gold_standard.csv")
FULL_PATH = os.path.join(PROJECT_ROOT, "data", "reviews.csv")
OUTPUT_PATH = os.path.join(PROJECT_ROOT, "data", "labeled_reviews.csv")


def tfidf_svm(X_train, X_test, y_train, y_test):
    t = time.time()
    tfidf = TfidfVectorizer(max_features=10000, ngram_range=(1, 2), min_df=2, sublinear_tf=True)
    X_tr = tfidf.fit_transform(X_train)
    X_te = tfidf.transform(X_test)
    clf = LinearSVC(C=1.0, class_weight='balanced', max_iter=10000)
    clf.fit(X_tr, y_train)
    f1 = f1_score(y_test, clf.predict(X_te), average='macro')
    print(f"  TF-IDF+SVM: {f1:.4f} ({time.time()-t:.1f}s)")
    return {'name': 'TF-IDF+SVM', 'f1': f1, 'type': 'tfidf', 'clf': 'svm'}


def tfidf_logreg(X_train, X_test, y_train, y_test):
    t = time.time()
    tfidf = TfidfVectorizer(max_features=10000, ngram_range=(1, 2), min_df=2, sublinear_tf=True)
    X_tr = tfidf.fit_transform(X_train)
    X_te = tfidf.transform(X_test)
    clf = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
    clf.fit(X_tr, y_train)
    f1 = f1_score(y_test, clf.predict(X_te), average='macro')
    print(f"  TF-IDF+LogReg: {f1:.4f} ({time.time()-t:.1f}s)")
    return {'name': 'TF-IDF+LogReg', 'f1': f1, 'type': 'tfidf', 'clf': 'logreg'}


def embed_logreg(X_train, X_test, y_train, y_test, model_name, model_path):
    t = time.time()
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_path)

    prefix = "query: " if "e5" in model_path else ""
    X_tr = model.encode([prefix + str(x) for x in X_train], show_progress_bar=False, batch_size=32)
    X_te = model.encode([prefix + str(x) for x in X_test], show_progress_bar=False, batch_size=32)

    clf = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
    clf.fit(X_tr, y_train)
    f1 = f1_score(y_test, clf.predict(X_te), average='macro')
    print(f"  {model_name}+LogReg: {f1:.4f} ({time.time()-t:.1f}s)")
    return {'name': f'{model_name}+LogReg', 'f1': f1, 'type': 'embed', 'model': model_path}


def apply_best(winner, gold_df, full_df):
    texts = full_df['review_text'].fillna('').astype(str).tolist()
    X_gold = gold_df['review_text'].tolist()

    if winner['type'] == 'tfidf':
        tfidf = TfidfVectorizer(max_features=10000, ngram_range=(1, 2), min_df=2, sublinear_tf=True)
        X_g = tfidf.fit_transform(X_gold)
        if winner['clf'] == 'svm':
            clf = LinearSVC(C=1.0, class_weight='balanced', max_iter=10000)
        else:
            clf = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
        clf.fit(X_g, gold_df[winner['target']].tolist())

        preds = []
        for i in tqdm(range(0, len(texts), 50000)):
            preds.extend(clf.predict(tfidf.transform(texts[i:i+50000])))
        return preds

    elif winner['type'] == 'embed':
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(winner['model'])
        prefix = "query: " if "e5" in winner['model'] else ""

        X_g = model.encode([prefix + x for x in X_gold], show_progress_bar=True, batch_size=64)
        clf = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
        clf.fit(X_g, gold_df[winner['target']].tolist())

        preds = []
        for i in tqdm(range(0, len(texts), 5000)):
            batch = [prefix + x for x in texts[i:i+5000]]
            emb = model.encode(batch, show_progress_bar=False, batch_size=64)
            preds.extend(clf.predict(emb))
        return preds


def main():
    print("Loading data...")
    gold = pd.read_csv(GOLD_PATH)
    gold = gold[['review_text', 'aspect', 'label']].dropna()
    gold['review_text'] = gold['review_text'].astype(str)
    gold = gold[gold['review_text'].str.len() > 0]
    print(f"Gold: {len(gold)}")

    X = gold['review_text']
    X_tr, X_te, y_asp_tr, y_asp_te, y_sent_tr, y_sent_te = train_test_split(
        X, gold['aspect'], gold['label'], test_size=0.2, random_state=42
    )

    # aspect
    print("\n[Aspect]")
    asp_results = [
        tfidf_svm(X_tr, X_te, y_asp_tr, y_asp_te),
        tfidf_logreg(X_tr, X_te, y_asp_tr, y_asp_te),
        embed_logreg(X_tr, X_te, y_asp_tr, y_asp_te, "MiniLM", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
        embed_logreg(X_tr, X_te, y_asp_tr, y_asp_te, "LaBSE", "sentence-transformers/LaBSE"),
        embed_logreg(X_tr, X_te, y_asp_tr, y_asp_te, "E5", "intfloat/multilingual-e5-base"),
    ]

    # sentiment
    print("\n[Sentiment]")
    sent_results = [
        tfidf_svm(X_tr, X_te, y_sent_tr, y_sent_te),
        tfidf_logreg(X_tr, X_te, y_sent_tr, y_sent_te),
        embed_logreg(X_tr, X_te, y_sent_tr, y_sent_te, "MiniLM", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
        embed_logreg(X_tr, X_te, y_sent_tr, y_sent_te, "LaBSE", "sentence-transformers/LaBSE"),
        embed_logreg(X_tr, X_te, y_sent_tr, y_sent_te, "E5", "intfloat/multilingual-e5-base"),
    ]

    asp_winner = max(asp_results, key=lambda x: x['f1'])
    sent_winner = max(sent_results, key=lambda x: x['f1'])
    asp_winner['target'] = 'aspect'
    sent_winner['target'] = 'label'

    print(f"\nWinners: Aspect={asp_winner['name']} ({asp_winner['f1']:.4f}), Sentiment={sent_winner['name']} ({sent_winner['f1']:.4f})")

    # apply to full
    print("\nApplying to full dataset...")
    full = pd.read_csv(FULL_PATH)
    full['review_text'] = full['review_text'].fillna('').astype(str)
    print(f"Full: {len(full):,}")

    full['predicted_aspect'] = apply_best(asp_winner, gold, full)
    full['predicted_sentiment'] = apply_best(sent_winner, gold, full)
    full.to_csv(OUTPUT_PATH, index=False)

    print(f"\nSaved to {OUTPUT_PATH}")
    print(full['predicted_aspect'].value_counts())
    print(full['predicted_sentiment'].value_counts())


if __name__ == "__main__":
    main()
