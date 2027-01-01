# Daily trends digest agent

This Python project reads five food-industry RSS feeds and produces a daily Markdown digest with five stories, source links and suggested brand posts.

## Files

| File | Purpose |
| --- | --- |
| `digest.py` | Fetches feeds, selects stories and writes the digest. |
| `feeds.json` | Lists the five publishers and their RSS URLs. |
| `test_digest.py` | Runs offline unit tests. |
| `sample-digest.md` | Shows a digest using fictional example stories. |
| `run_daily.bat` | Starts a live digest on Windows. |

## Run on Windows

Install Python 3.10 or newer. No extra Python packages or API keys are required. Open the project folder in File Explorer, click its address bar, type `powershell` and press Enter.

Try the offline demo first.

```powershell
python digest.py --demo
```

Run the live digest while connected to the internet.

```powershell
python digest.py
```

The output is printed in the terminal and saved in `digests/YYYY-MM-DD.md` using the UTC date. Running again on the same day replaces that day's file. To choose another location or coverage window, run

```powershell
python digest.py --days 7 --output my-digest.md
```

## How it works

1. Read the feed list and fetch RSS or Atom data from each publisher.
2. Extract titles, links, publication dates and feed summaries. Ignore items without a usable title, link or date.
3. Filter to the selected time window, remove duplicate links and near-identical headlines, and favor recent stories from different publishers.
4. Select five stories. Each entry includes its publication date, a source link, a short feed-based summary and a suggested post idea.
5. Save the Markdown file. Feed failures are reported as warnings. If fewer than five distinct stories remain, the program exits without writing a digest.

The default window is 14 days because some publishers may have quiet periods. Entries older than 24 hours are labeled. Summaries use short excerpts from the feeds, and ideas use topic-based templates. The program does not use a language model or read full articles. Review the source and the proposed idea before posting.

## Sources

The configured feeds are Food Dive, Food Business News, Food Manufacture, FoodSafetyTech and FoodNavigator. Feed availability can change. Edit `feeds.json` to replace a feed if needed.

## Tests

```powershell
python -m unittest -v
```

The tests use local examples and do not require internet access. The offline demo also uses fictional stories and example.org links.

## Run daily on Windows

You can run `run_daily.bat` manually or use Windows Task Scheduler to run it daily. In Task Scheduler, choose **Create Basic Task**, give it a name, select **Daily**, and choose a time. For **Start a program**, browse to `run_daily.bat` in this folder. Finish the setup and run the task once to check that a file appears in `digests`. Python must be available to the scheduled task.

## Share the project

Upload the project files to a GitHub repository. Include this README and the sample digest. You can also add a reviewed live digest if useful. Submit the repository link on the matching quest page.
