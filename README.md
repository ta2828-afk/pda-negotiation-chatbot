# PDA Negotiation Chatbot

A scripted negotiation chatbot for a post-deal affirmation (PDA) study. The bot is the seller of a widget and the participant is the buyer. An AI model reads each participant message, and every reply the bot sends comes from a fixed script, so participants in the same condition see the same wording.

**Live site:** https://pda-negotiation-chatbot.vercel.app

## Conditions

The `condition` URL parameter sets the closing statement the bot sends when the negotiation ends, with or without a deal.

| `condition` | Closing statement |
| --- | --- |
| `None` | none (control) |
| `HardBargain` | "you drive a hard bargain!" |
| `Great` | "it was great negotiating with you!" |

Opening the site without a `condition` shows the researcher view: a dropdown to switch conditions and a live readout of the bot's state.

## URL parameters

| Parameter | Purpose |
| --- | --- |
| `condition` | `None`, `HardBargain` or `Great` |
| `partner` | Seller name shown to the participant (default: Participant #4127) |
| `rid` | Qualtrics ResponseID; a refreshed page resumes the same chat |
| `fast=1` | Faster typing, for testing only |

## How the bot negotiates

- Asking price $12,000. Price ladder: $12,000, $11,000, $10,200, $10,200, $9,500, $8,900, $8,900, $8,500, $8,200, $8,000. A repeated price is a hold.
- The bot moves down the ladder only when the buyer raises their offer; a repeated or lower offer gets a hold.
- An offer at or above the bot's next step is accepted after a confirmation ("Do we have a deal?"). At $8,000 the bot accepts any offer from $7,000.
- After three offers without movement, the bot asks whether to keep negotiating. After repeating its final price three times, it ends without a deal.
- Offers above the asking price are confirmed and flagged in the data.
- If the buyer stops replying, the bot checks in after 2 minutes and ends the chat after 10 minutes.

When the chat ends, a gray status line appears and the text box locks. In the two closing conditions, typing dots appear at 2 seconds and the closing statement at 5 seconds. At 10 seconds, in every condition, the results are sent to the survey.

Seller messages are written in a casual chat style: lowercase, with no period at the end.

## Data sent to Qualtrics

The page sends a `PDA_CHAT_COMPLETE` message to the parent page and saves these embedded data fields:

| Field | Meaning |
| --- | --- |
| `deal_reached` | 1 if a deal was reached, else 0 |
| `deal_price` | Final price in dollars (0 if no deal) |
| `deal_round` | Number of buyer offers |
| `ended_how` | `deal`, `stalemate_no_deal`, `final_price_no_deal`, `buyer_walked_away` or `inactivity` |
| `closing_condition` | Condition the bot ran |
| `closing_shown` | 1 if the closing statement appeared |
| `first_offer` | Buyer's first offer |
| `last_seller_price` | Bot's last asking price |
| `ladder_step` | Bot's last step on the ladder |
| `stalemate_asked` | Times the bot asked whether to keep negotiating |
| `offer_over_10k` | 1 if an offer or the final price was above $10,000 |
| `offer_above_ask` | 1 if the buyer offered more than the asking price |
| `confirms_declined` | Times the buyer declined a deal confirmation |
| `bonus` | Participant bonus in dollars: $0.10 for each full $100 the final price is below $10,000, up to $0.50; $0.00 with no deal |
| `partner_label` | Seller name shown |
| `chat_log` | Full chat as JSON |
| `chat_transcript` | Readable transcript |

## Qualtrics setup

1. In the survey flow, set `Condition` to `None`, `HardBargain` or `Great` with an evenly presented randomizer, and add the fields above as embedded data.
2. In a Text / Graphic question, paste in HTML view:

```html
<iframe src="https://pda-negotiation-chatbot.vercel.app/?condition=${e://Field/Condition}&rid=${e://Field/ResponseID}" style="width:100%;height:720px;border:0;border-radius:12px"></iframe>
```

3. Add this JavaScript to the same question. It hides Next until the chat finishes and saves the fields:

```javascript
Qualtrics.SurveyEngine.addOnload(function () {
  var q = this;
  q.hideNextButton();
  window.addEventListener("message", function (e) {
    try { if (!/\.vercel\.app$/.test(new URL(e.origin).hostname)) return; } catch (err) { return; }
    var d = e.data;
    if (!d || d.type !== "PDA_CHAT_COMPLETE") return;
    for (var k in d) { if (k !== "type") Qualtrics.SurveyEngine.setEmbeddedData(k, d[k]); }
    q.showNextButton();
  });
});
```

## Files

| File | Contents |
| --- | --- |
| `public/index.html` | Chat page, scripted lines and negotiation rules (all settings in Section 1) |
| `server.py` | Flask server: serves the page and the `/pda_understand` endpoint that reads messages |
| `requirements.txt` | Python packages |
| `.env.example` | Template for the API key file |
| `Dockerfile` | Container setup for running the server |

## Running locally

```bash
cp .env.example .env        # then add the API key to .env
pip install -r requirements.txt
python server.py            # open http://localhost:7860
```

## Deployment

The site is hosted on Vercel and redeploys automatically after each commit to `main`. The API key is set in the Vercel project under Settings → Environment Variables as `ANTHROPIC_API_KEY`; it is never stored in this repository.
