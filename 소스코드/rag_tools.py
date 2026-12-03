"""조항 단위 문자 n-gram TF-IDF 검색."""
import json
import math
import re
from collections import Counter

from config import POLICY_PATH


def grams(text):
    words = re.findall(r"[가-힣a-z0-9]+", text.lower())
    return Counter(
        token
        for word in words
        for token in [word, *(word[i:i+2] for i in range(len(word)-1))]
    )


class PolicyIndex:
    def __init__(self, path=POLICY_PATH):
        self.clauses = json.loads(path.read_text(encoding="utf-8"))
        counts = [grams(f"{doc['title']} {doc['text']}") for doc in self.clauses]
        df = Counter(term for count in counts for term in count)
        self.idf = {term: 1 + math.log((1 + len(counts)) / (1 + freq)) for term, freq in df.items()}
        self.vectors = [self.vector(count) for count in counts]

    def vector(self, count):
        weighted = {term: value * self.idf[term] for term, value in count.items() if term in self.idf}
        norm = math.sqrt(sum(value * value for value in weighted.values())) or 1
        return {term: value / norm for term, value in weighted.items()}

    def search(self, query, assignment=None):
        vector = self.vector(grams(query))
        scored = []
        for clause, candidate in zip(self.clauses, self.vectors, strict=True):
            if clause.get("assignment") not in (None, assignment):
                continue
            score = sum(value * candidate.get(term, 0) for term, value in vector.items())
            if score > 0:
                scored.append((score, clause))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [{**clause, "score": round(score, 4)} for score, clause in scored[:2]]
