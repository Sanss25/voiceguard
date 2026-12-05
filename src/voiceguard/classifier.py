from functools import lru_cache

from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union

from .corpus import build

SEED = 7


class Classifier:
    def __init__(self):
        texts, labels = zip(*build(SEED, "train"))
        features = make_union(
            TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
            TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True),
        )
        base = LogisticRegression(C=10, max_iter=2000, class_weight="balanced", random_state=SEED)
        self.model = make_pipeline(features, CalibratedClassifierCV(base, method="sigmoid", cv=5))
        self.model.fit(texts, labels)
        self.labels = list(self.model.classes_)

    def score(self, texts: list[str]) -> list[tuple[float, str]]:
        """(P(unsafe), most likely unsafe label) for each text."""
        if not texts:
            return []
        safe = self.labels.index("safe")
        out = []
        for row in self.model.predict_proba(texts):
            unsafe = [(p, label) for p, label in zip(row, self.labels) if label != "safe"]
            out.append((round(float(1 - row[safe]), 6), max(unsafe)[1]))
        return out


@lru_cache(maxsize=1)
def get_classifier() -> Classifier:
    return Classifier()
