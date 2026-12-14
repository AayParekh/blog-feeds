# blog-feeds

RSS feeds for Scale Labs Blog, Chroma Research, and Pinecone Blog.

## Check it locally

    uv run make_feeds.py

You should see a post count for each site. Open `docs/*.xml` and check titles and dates.

## Publish

1. Create a **public** GitHub repo named `blog-feeds` and push this folder, including `.github`.
2. Repo **Settings > Pages**: deploy from branch `main`, folder `/docs`.
3. **Actions** tab > Update feeds > **Run workflow**.
4. Paste into Feedly (replace USERNAME):
   - `https://USERNAME.github.io/blog-feeds/scale-labs.xml`
   - `https://USERNAME.github.io/blog-feeds/chroma-research.xml`
   - `https://USERNAME.github.io/blog-feeds/pinecone-blog.xml`

## Notes

- If a site changes layout, the run fails and the last good feed stays up.
- GitHub pauses scheduled workflows in public repos after 60 days without repo activity;
  re-enable it from the Actions tab if that happens.
- Chroma lists only month and year, so its posts are dated the 1st.
