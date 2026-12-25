"""Builds the synthetic training dataset data/complaints.csv."""
import csv, itertools, random
random.seed(7)
C = {
 "Road": ["pothole on the road","road is badly damaged","broken road surface","footpath slabs are broken","road caved in"],
 "Water Supply": ["no drinking water supply","water pipe is leaking","dirty water from tap","borewell motor not working","low water pressure"],
 "Electricity": ["power cut","electric wire hanging low","transformer is sparking","electric pole is damaged","voltage fluctuation"],
 "Streetlight": ["street light not working","street lamp is broken","street lights off at night","dark street with no lamp","street light on during day"],
 "Garbage": ["garbage not collected","waste dumped on roadside","dustbin is overflowing","bad smell from trash heap","people burning garbage"],
 "Drainage": ["drain is blocked","sewage overflowing","open drain without cover","stagnant water in gutter","manhole is open"],
 "Public Health": ["mosquito breeding","stray dogs attacking","dead animal lying","public toilet is very dirty","dengue fever spreading"],
}
places = ["near the bus stand","near the school","in our street","beside the temple","at the market","in front of my house","near the hospital","in ward 4"]
tails = {"High": ["it is dangerous","someone got injured","children are at risk","urgent help needed","accident may happen"],
         "Medium": ["for three days","for the past week","many people are affected","it is getting worse"],
         "Low": ["please check when possible","small issue","kindly look into it","minor inconvenience"]}
rows = []
for cat, issues in C.items():
    for issue, (pr, ts) in itertools.product(issues, tails.items()):
        for _ in range(4):
            words = [issue, random.choice(places), random.choice(ts)]
            rows.append((" ".join(words), cat, pr))
random.shuffle(rows)
with open("data/complaints.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["text", "category", "priority"]); w.writerows(rows)
print(len(rows), "rows written")
