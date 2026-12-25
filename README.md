# CivicLens AI

## Run
1. Install Python 3.10 or newer (tick "Add Python to PATH").
2. Unzip. Windows: double-click `run.bat`. Mac/Linux: `sh run.sh`.
3. The site opens at http://127.0.0.1:5000 (first run needs internet to install libraries).

## Admin logins (password `Admin@123`)
- coordinator@civiclens.in (all districts)
- mandya@civiclens.in, mysuru@civiclens.in, bengaluru@civiclens.in

Citizens register from the home page.

## Model
TF-IDF + Logistic Regression predicts category and priority, trained on `data/complaints.csv`.
The dataset is SYNTHETIC (made by `make_dataset.py`), so test accuracy does not show real-world accuracy.
Retrain after editing the CSV: `python train.py`.

## Limits
- Duplicate check: same district and category, within 500 m (or same PIN), similar text.
- District detection from PIN/GPS is approximate; citizens can choose it manually.
- Phone numbers in the service directory are placeholders.
- Local demo only, not hardened for public hosting.
