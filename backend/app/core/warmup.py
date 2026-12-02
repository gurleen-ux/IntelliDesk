import logging

logger = logging.getLogger(__name__)


def warm_up() -> None:
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        m = TfidfVectorizer(stop_words="english").fit_transform(["warm up the retrieval engine", "retrieval engine"])
        cosine_similarity(m[0], m[1])
        logger.info("retrieval engine warmed up")
    except Exception:
        logger.exception("warm-up failed")
