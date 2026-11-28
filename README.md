# idc-agentes

Daily low-stock alert for stores running on Tiny ERP (Olist).

The script queries the Tiny API, finds active products whose balance is below their minimum stock, calculates how many units to reorder and emails an HTML report.

## Why

Checking minimum stock product by product inside the ERP is slow and easy to forget. When an item runs out, the marketplace listing pauses and the sale goes to a competitor. This runs on its own and delivers the shopping list.

## How it works

1. Lists every active product through the Tiny API v2, page by page.
2. Fetches the balance and the minimum stock of each product.
3. Keeps the ones below the minimum and suggests a reorder quantity (`minimum stock - balance`, at least 1 unit).
4. Sorts by the most critical items and builds the HTML report.
5. Sends the email through Gmail. Products whose lookup failed are counted and listed in the report.

## Configuration

Set these environment variables:

| Variable | Description |
| --- | --- |
| `TINY_API_TOKEN` | Tiny ERP API v2 token |
| `GMAIL_USER` | Gmail account that sends the report |
| `GMAIL_APP_PASSWORD` | Gmail app password (not the account password) |
| `EMAIL_DESTINO` | Address that receives the report |

## Run

Locally (Python 3.11):

```bash
pip install -r requirements.txt
python main.py
```

With Docker:

```bash
docker build -t idc-agentes .
docker run --rm \
  -e TINY_API_TOKEN=... \
  -e GMAIL_USER=... \
  -e GMAIL_APP_PASSWORD=... \
  -e EMAIL_DESTINO=... \
  idc-agentes
```

Schedule it once a day with cron or your host's scheduler.

## Known limitations

- Two API calls per product with a fixed delay between them, so large catalogs take a while.
- No automatic retry when a call fails.

## Roadmap

- [ ] Retry with backoff on API calls
- [ ] Tests with `pytest`, mocking the Tiny responses
- [ ] `logging` instead of `print`
- [ ] Type hints

## Stack

Python, `requests`, Docker.
