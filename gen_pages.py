# Runs by itself on GitHub every time catalog.json or a photo is uploaded.
# It makes WebP photos + one page per work (w/CODE.html) + sitemap.xml and saves them in the repo.
name: Build work pages and WebP

on:
  push:
    paths:
      - 'catalog.json'
      - '**.jpg'
      - 'gen_pages.py'
  workflow_dispatch:

permissions:
  contents: write

concurrency:
  group: gen-pages
  cancel-in-progress: false

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: pip install pillow
      - run: python gen_pages.py .
      - name: Save results
        run: |
          git config user.name "shelfkhas-bot"
          git config user.email "shelfkhas-bot@users.noreply.github.com"
          git add -A w sitemap.xml '*.webp'
          if git diff --cached --quiet; then echo "nothing new"; else
            git commit -m "auto: work pages + webp"
            git pull --rebase -q
            git push
          fi
