from flask import abort, redirect, render_template, request, url_for

from splent_io.splent_feature_post import post_bp
from splent_io.splent_feature_post.models import Category, Post
from splent_framework.dates import utcnow
from splent_framework.admin import Panel
from splent_framework.decorators.decorators import role_required
from splent_framework.roles import PANEL_ROLES
from splent_framework.services.service_locator import service_proxy
from splent_framework.settings.settings_schema import get_config


post_service = service_proxy("PostService")


# =====================================================================
# PUBLIC, the blog index and category archives. Both are registered
# dynamically in __init__.py from the configurable POST_INDEX_PATH
# (default /blog), like the permalink route that serves post detail.
# =====================================================================
def _page_size():
    # Panel value first, then POST_PAGE_SIZE, then the schema default.
    return get_config("post").get("page_size") or 10


def index():
    page = request.args.get("page", 1, type=int)
    posts = post_service.published_page(page, _page_size())
    return render_template(
        "post/list.html",
        posts=posts.items,
        page=posts.page,
        total_pages=posts.pages,
        prev_url=url_for("post.index", page=posts.prev_num) if posts.has_prev else None,
        next_url=url_for("post.index", page=posts.next_num) if posts.has_next else None,
    )


def category(slug):
    cat = post_service.get_category_by_slug(slug)
    if cat is None:
        abort(404)
    page = request.args.get("page", 1, type=int)
    posts = post_service.published_page_by_category(cat, page, _page_size())
    return render_template(
        "post/list.html",
        posts=posts.items,
        category=cat,
        page=posts.page,
        total_pages=posts.pages,
        prev_url=(
            url_for("post.category", slug=slug, page=posts.prev_num)
            if posts.has_prev
            else None
        ),
        next_url=(
            url_for("post.category", slug=slug, page=posts.next_num)
            if posts.has_next
            else None
        ),
    )


# =====================================================================
# Helpers
# =====================================================================
def _media_images():
    """Image media items for the reusable media picker (featured image)."""
    try:
        return [m for m in service_proxy("MediaService").list_recent() if m.is_image]
    except Exception:
        return []


# =====================================================================
# ADMIN, posts
# =====================================================================
class PostPanel(Panel):
    """The posts, whose form also carries their categories."""

    def read(self, form):
        values, errors = super().read(form)
        for name, usual in (("status", "published"), ("comment_status", "open")):
            if values.get(name) == "":
                values[name] = usual
        # A post is dated when it is saved unless the form says when.
        if not errors and not values.get("published_at"):
            values["published_at"] = utcnow()
        ids = form.getlist("categories", type=int)
        values["categories"] = (
            Category.query.filter(Category.id.in_(ids)).all() if ids else []
        )
        return values, errors

    def saved(self, item):
        """The list, or with "Save and preview" what was just saved."""
        if request.form.get("action") == "preview":
            return redirect(url_for("post.admin_preview", post_id=item.id))
        return super().saved(item)


panel = PostPanel(post_bp, Post, order=("-published_at",))
admin = post_bp.group("/admin/posts", role_required(*PANEL_ROLES))


@admin.get("")
def admin_index():
    return panel.index()


@admin.route("/new", methods=["GET", "POST"])
def admin_new():
    return panel.new(categories=post_service.categories(), media=_media_images())


@admin.route("/<int:post_id>/edit", methods=["GET", "POST"])
def admin_edit(post_id):
    return panel.edit(
        post_id, categories=post_service.categories(), media=_media_images()
    )


@admin.get("/<int:post_id>/preview")
def admin_preview(post_id):
    """The post exactly as the public detail template renders it.

    Panel-only and deliberately blind to status and schedule, so drafts and
    scheduled posts can be checked before their time. The template shows a
    preview bar on top so the screen cannot be mistaken for the live page.
    """
    post = Post.query.get_or_404(post_id)
    return render_template(
        "post/detail.html",
        post=post,
        related=post_service.related(post),
        preview=True,
    )


@admin.post("/<int:post_id>/delete")
def admin_delete(post_id):
    return panel.delete(post_id)
