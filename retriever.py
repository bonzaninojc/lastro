"""Sparse supervised query-to-article retriever for the local legal index."""
import math
import re
import unicodedata


PREFIX = re.compile(
    r"\b(?:art(?:igo)?\.?\s*\d+[º°]?(?:-[a-z])?|(?:codigo penal(?: brasileiro)?|cp)\b)", re.I
)
STOP = set("a o as os da de do das dos no na em um uma e por qual que se para com ao aos "
           "como pode posso quero pena penas penal crime crimes aborda estabelece previsto brasileira brasileiro".split())


def folded(value):
    return "".join(char for char in unicodedata.normalize("NFD", value.casefold())
                   if not unicodedata.combining(char))


def query_features(question):
    words = [word for word in re.findall(r"[a-z]+", PREFIX.sub(" ", folded(question))) if word not in STOP]
    return set(words) | {f"{left} {right}" for left, right in zip(words, words[1:])}


class LearnedRetriever:
    def __init__(self, model):
        self.features = model["features"]

    def rank(self, question, limit=12):
        known = self.features.keys() & query_features(question)
        normalization = math.sqrt(sum(self.features[feature][0] ** 2 for feature in known))
        if not normalization:
            return {}
        scores = {}
        for feature in sorted(known):
            idf, weights = self.features[feature]
            for article, weight in weights:
                scores[article] = scores.get(article, 0.0) + idf * weight / normalization
        return dict(sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:limit])
