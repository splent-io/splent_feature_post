# splent_feature_post

The `post` feature of a [SPLENT](https://splent.io) product line.

A SPLENT feature is a Python package that a product composes with others.
Its models, routes, services, templates and hooks are registered when the
product starts. What this feature provides and requires is listed in the
`[tool.splent.contract]` section of `pyproject.toml`, which
`splent feature:contract --write` keeps in sync with the source.

## What it does

Blog posts with categories. The public index lives at `POST_INDEX_PATH`
(`/blog` by default), each category at `<index>/category/<slug>`, and each
post at the permalink `POST_PERMALINK` describes (`/%Y/%m/%d/%postname%` by
default). A draft, or a published post dated in the future, answers 404
until its time comes. The home page gets a latest posts section through the
`home.section` hook.

The panel manages the posts at `/admin/posts`, where they are written,
edited, previewed before they go live and deleted.

## Access

The screens under `/admin/posts` open for the accounts whose role is
`admin` or `staff`, the same pair the admin dashboard lets in. Any other
signed-in account gets 403 and does not see the Posts link in the sidebar,
and an anonymous visitor is sent to log in. The public blog stays open to
everyone.

A product cannot change these roles. There is no setting for them, and a
refinement cannot loosen them either, because it may add routes to this
feature but never replace one of its own. To let a person manage the posts,
give their account the staff role.

```bash
splent feature:auth set-role someone@example.com staff
```

## Use it in a product

```bash
splent feature:add splent_feature_post
```

## Develop

```bash
splent feature:test splent_feature_post
splent feature:contract splent_feature_post
```

## Release

```bash
splent feature:release splent_feature_post --dry-run --bump patch
splent feature:release splent_feature_post
```

The first command rehearses the release and changes nothing. The second
publishes it to the git forge and to PyPI, and a PyPI version is permanent.
