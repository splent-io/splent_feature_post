from splent_io.splent_feature_post.models import Category, Post
from splent_framework.repositories.BaseRepository import BaseRepository


class PostRepository(BaseRepository):
    def __init__(self):
        super().__init__(Post)

    def by_slug(self, slug) -> Post | None:
        return Post.query.filter_by(slug=slug).first()

    @staticmethod
    def _public(moment):
        """The query of what the public sees at ``moment``, newest first.

        A published post dated later is scheduled; the comparison IS the
        scheduler, so no cron is needed. Every public listing goes through
        this.
        """
        return Post.query.filter(
            Post.status == "published",
            Post.published_at <= moment,
        ).order_by(Post.published_at.desc())

    def published(self, moment) -> list[Post]:
        return self._public(moment).all()

    def published_page(self, moment, page, per_page):
        return self._public(moment).paginate(
            page=page, per_page=per_page, error_out=False
        )

    def published_page_in(self, category_id, moment, page, per_page):
        return (
            self._public(moment)
            .filter(Post.categories.any(Category.id == category_id))
            .paginate(page=page, per_page=per_page, error_out=False)
        )

    def published_besides(self, post_id, moment, limit, category_ids=None):
        """The latest other posts, of any of ``category_ids`` when given."""
        query = self._public(moment).filter(Post.id != post_id)
        if category_ids is not None:
            query = query.filter(Post.categories.any(Category.id.in_(category_ids)))
        return query.limit(limit).all()


class CategoryRepository(BaseRepository):
    def __init__(self):
        super().__init__(Category)

    def by_name(self) -> list[Category]:
        return Category.query.order_by(Category.name.asc()).all()

    def by_slug(self, slug) -> Category | None:
        return Category.query.filter_by(slug=slug).first()

    def some(self, ids) -> list[Category]:
        return Category.query.filter(Category.id.in_(ids)).all()
