#!/usr/bin/env python3
"""Run hypothesis tests on labeled review data."""

import pandas as pd
import numpy as np
import os
from scipy import stats
import warnings
warnings.filterwarnings('ignore')

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(PROJECT_ROOT, "data", "labeled_reviews.csv")

print("Loading data...")
df = pd.read_csv(DATA_PATH)
print(f"Sentences: {len(df):,}, Reviews: {df['review_id'].nunique():,}")

# aggregate by review
reviews = df.groupby('review_id').agg({
    'sentence_text': 'count',
    'predicted_aspect': lambda x: x.nunique(),
    'rating_score': 'first',
    'original_review': 'first',
    'predicted_sentiment': list
}).reset_index()
reviews.columns = ['review_id', 'sent_count', 'aspect_count', 'rating', 'text', 'sentiments']
reviews['length'] = reviews['text'].str.len()
reviews = reviews.dropna(subset=['rating'])


# Q1: aspect count vs rating
print("\n[Q1] Aspect count vs Rating")

def cat_aspects(n):
    return '4+' if n >= 4 else str(n)

reviews['asp_cat'] = reviews['aspect_count'].apply(cat_aspects)
aspect_means = reviews.groupby('asp_cat')['rating'].mean()

groups = [reviews[reviews['asp_cat'] == c]['rating'].values for c in ['1', '2', '3', '4+']]
f, p = stats.f_oneway(*groups)
print(f"ANOVA F={f:.2f}, p={p:.2e}")
for cat in ['1', '2', '3', '4+']:
    print(f"  {cat} aspects: mean={aspect_means[cat]:.2f}")


# Q2: length vs rating
print("\n[Q2] Review length vs Rating")
corr, p_corr = stats.pearsonr(reviews['length'], reviews['rating'])
print(f"Pearson r={corr:.4f}, p={p_corr:.2e}")
print("Longer reviews -> " + ("lower" if corr < 0 else "higher") + " ratings")


# Q3: primacy vs recency
print("\n[Q3] Primacy vs Recency effect")

def get_positions(g):
    g = g.sort_values('sentence_index')
    return pd.Series({
        'first': g['predicted_sentiment'].iloc[0],
        'last': g['predicted_sentiment'].iloc[-1],
        'rating': g['rating_score'].iloc[0],
        'n_sent': len(g)
    })

pos = df.groupby('review_id').apply(get_positions).reset_index()
pos = pos[pos['n_sent'] >= 2].dropna(subset=['rating'])

# primacy
pos_first = pos[pos['first'] == 'pos']['rating']
neg_first = pos[pos['first'] == 'neg']['rating']
t1, p1 = stats.ttest_ind(pos_first, neg_first)
diff1 = pos_first.mean() - neg_first.mean()
print(f"Primacy: pos-first={pos_first.mean():.2f}, neg-first={neg_first.mean():.2f}, diff={diff1:+.2f}, p={p1:.2e}")

# recency
pos_last = pos[pos['last'] == 'pos']['rating']
neg_last = pos[pos['last'] == 'neg']['rating']
t2, p2 = stats.ttest_ind(pos_last, neg_last)
diff2 = pos_last.mean() - neg_last.mean()
print(f"Recency: pos-last={pos_last.mean():.2f}, neg-last={neg_last.mean():.2f}, diff={diff2:+.2f}, p={p2:.2e}")

stronger = "Primacy" if abs(diff1) > abs(diff2) else "Recency"
print(f"Winner: {stronger} ({abs(diff1)/abs(diff2):.2f}x stronger)" if stronger == "Primacy" else f"Winner: {stronger}")


# Q4: nationality signature
print("\n[Q4] Nationality signature patterns")
if 'reviewer_nationality' in df.columns:
    nat_sent = df.groupby('reviewer_nationality')['predicted_sentiment'].value_counts(normalize=True).unstack(fill_value=0)
    if 'pos' in nat_sent.columns and 'neg' in nat_sent.columns:
        nat_sent['pos_ratio'] = nat_sent['pos'] / (nat_sent['pos'] + nat_sent['neg'])
        top5 = nat_sent.nlargest(5, 'pos_ratio')[['pos_ratio']]
        bot5 = nat_sent.nsmallest(5, 'pos_ratio')[['pos_ratio']]
        print("Most positive:")
        for nat, row in top5.iterrows():
            print(f"  {nat}: {row['pos_ratio']*100:.1f}% positive")
        print("Most negative:")
        for nat, row in bot5.iterrows():
            print(f"  {nat}: {row['pos_ratio']*100:.1f}% positive")
else:
    print("No nationality data")


print("\nDone!")
