"""Trains the category and priority models from data/complaints.csv."""
import os, joblib, pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline

def train():
    os.makedirs("model", exist_ok=True)
    df = pd.read_csv("data/complaints.csv")
    models = {}
    for target in ("category", "priority"):
        Xtr, Xte, ytr, yte = train_test_split(df.text, df[target], test_size=0.2, random_state=42, stratify=df[target])
        m = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), stop_words="english"), LogisticRegression(max_iter=1000, C=5))
        m.fit(Xtr, ytr)
        print(f"{target} test accuracy (synthetic data): {m.score(Xte, yte):.2%}")
        models[target] = m.fit(df.text, df[target])
    joblib.dump(models, "model/models.joblib")

if __name__ == "__main__":
    train()
