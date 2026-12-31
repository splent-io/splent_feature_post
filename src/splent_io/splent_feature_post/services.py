from splent_io.splent_feature_post.repositories import (
    CategoryRepository,
    PostRepository,
)
from splent_framework.dates import utcnow
from splent_framework.services.BaseService import BaseService


class PostService(BaseService):
    def __init__(self):
        super().__init__(PostRepository())
        self.category_repository = CategoryRepository()

    def get_by_slug(self, slug):
        return self.repository.by_slug(slug)

    def is_public(self, post):
        """Whether ``post`` may be served on its public permalink now."""
        return (
            post is not None
            and post.status == "published"
            and post.published_at is not None
            and post.published_at <= utcnow()
        )

    def published(self):
        return self.repository.published(utcnow())

    def published_page(self, page, per_page):
        """One page of publicly visible posts (newest first) as a Pagination.

        error_out=False so an out-of-range page renders the empty state
        instead of a 404.
        """
        return self.repository.published_page(utcnow(), page, per_page)

    def published_page_by_category(self, category, page, per_page):
        """One page of publicly visible posts in ``category`` (newest first)."""
        return self.repository.published_page_in(category.id, utcnow(), page, per_page)

    def categories(self):
        return self.category_repository.by_name()

    def categories_with(self, ids):
        return self.category_repository.some(ids) if ids else []

    def get_category_by_slug(self, slug):
        return self.category_repository.by_slug(slug)

    def related(self, post, limit=5):
        """Other publicly visible posts to surface alongside ``post``.

        Prefers posts that share at least one category with ``post`` (newest
        first), then fills any remaining slots with the most recent public
        posts. The given post is always excluded and no post appears twice.
        Returns a list (possibly empty).
        """
        if post is None:
            return []

        now = utcnow()
        related = []
        seen = {post.id}

        category_ids = [c.id for c in post.categories]
        if category_ids:
            same_category = self.repository.published_besides(
                post.id, now, limit, category_ids
            )
            for p in same_category:
                if p.id not in seen:
                    related.append(p)
                    seen.add(p.id)

        # Fall back to recent posts when there are not enough by category.
        if len(related) < limit:
            recent = self.repository.published_besides(post.id, now, limit + len(seen))
            for p in recent:
                if len(related) >= limit:
                    break
                if p.id not in seen:
                    related.append(p)
                    seen.add(p.id)

        return related[:limit]
