# server.py — Flask backend for the PDA (post-deal affirmation) negotiation bot
# Bot = SELLER of a widget, participant = BUYER. The page is public/index.html.
# Adds small_talk and confirm_answer readings.
# Separate project from the Study 4 ticket bot (chatbot_server).
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import anthropic
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder='public')
CORS(app)

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
UNDERSTAND_MODEL = os.getenv("UNDERSTAND_MODEL", "claude-haiku-4-5-20251001")


# ── PDA BOT: UNDERSTAND ─────────────────────────
# Used by static/pda.html (bot = SELLER of a widget, participant = BUYER).
# Same design as /understand: the AI only reads the buyer's message; the page's
# rulebook picks the scripted reply.
PDA_UNDERSTAND_PROMPT = """You read messages from a BUYER in an online chat where a SELLER is selling a widget.
Your job is only to describe what the buyer's latest message means. Do not write a reply.

Context:
- The seller is currently asking ${seller_price}.
- The buyer's latest offer so far: {buyer_offer}.
- {stalemate}
- {confirm}
{history}
Buyer's latest message: "{message}"

Return ONLY a JSON object with these keys:
"buyer_price": the price the BUYER is now offering to pay, as a number, or null.
   - Read "8,500", "8.5k", "8k", "eight thousand five hundred", "$9000?" as numbers.
   - Include new, restated or changed offers ("I said 8000", "ok 8,200", "still 8500"), and offers phrased as
     questions or arguments ("why not 8500?", "can't you do 8,500?", "would you take 9k?", "8500 is fair", "come on, 8k").
   - "meet in the middle" / "split the difference" = halfway between the buyer's latest offer and the seller's price,
     rounded to the nearest 100 (only if the buyer has made an offer; otherwise null).
   - NOT a buyer price: the seller's own number being rejected or questioned ("10,200 is too much",
     "why is it $11,000?", "why so expensive at 12k?"), prices seen elsewhere
     ("I saw one for $7,000 online"), what they paid for something else, a difference ("500 lower"),
     or a budget mentioned without offering it ("I only budgeted 7k" IS an offer of 7000; "my budget is tight" is not).
"accepts_seller_offer": true only if the buyer agrees to pay the seller's CURRENT asking price without naming a
   different number ("ok deal", "I'll take it", "fine, that works", "yes, {seller_price} works"). A plain "ok" or
   "hmm ok" that just acknowledges is NOT acceptance.
"stalemate_answer": only if the seller just asked whether to keep negotiating or call it: "continue", "stop", or null if unclear.
"confirm_answer": only if the seller just asked "do we have a deal at $X?": "yes" ("yes", "deal", "sounds good", "ok"),
   "no" ("no", "not yet", "I want it lower"), or null if unclear. Otherwise null.
"ends_negotiation": true if the buyer is leaving or refusing to continue ("no deal", "forget it", "bye", "I'll pass", "not worth it").
"pushback": true if the buyer says the price is too high / unaffordable without naming a number ("that's way too much", "out of my budget").
"asks_why": true if the buyer asks why the price is what it is ("why so expensive?", "what makes it worth that?").
"asks_flexibility": true if the buyer asks the seller to go lower without naming a number ("can you do better?", "any wiggle room?", "is it negotiable?").
"asks_seller_lowest": true if the buyer asks for the seller's lowest or best price.
"asks_about_item": true if the buyer asks about the widget itself (availability, condition, age, features, shipping, pickup).
"item_topic": if asks_about_item: one of "available", "condition", "works", "age", "warranty", "shipping", "other". Otherwise null.
"thinking": true if the buyer says they need a moment or will think about it.
"mentions_other_price": true if the buyer mentions a price elsewhere or another seller without making an offer.
"offtopic": true if the buyer asks or says something unrelated to the deal (personal questions, other topics).
"suspects_bot": true if the buyer asks or suggests the seller is a bot/AI/not real.
"abusive": true if the message is insulting or hostile.
"greeting_only": true if it is only a plain greeting ("hi", "hello").
"small_talk": if the message includes friendly small talk, one of: "how_are_you" ("how are you?"),
   "day" ("how's your day going?"), "plans" ("any plans this weekend?"), "thanks", "compliment" ("you're nice"),
   "nice_to_meet", "personal" (questions about the seller as a person: where they live, what they do),
   "reply" (the buyer answering the seller's own small-talk question, e.g. "good thanks, busy day"). Otherwise null.
"gibberish": true if the message is random characters or makes no sense.
Several keys can be true at once (e.g. a greeting with an offer: buyer_price set and greeting_only false).

Examples (seller asking $10,200, buyer's latest offer $8,000):
"how about 8.5k" -> {{"buyer_price":8500,"accepts_seller_offer":false,"stalemate_answer":null,"ends_negotiation":false,"pushback":false,"asks_why":false,"asks_flexibility":false,"asks_seller_lowest":false,"asks_about_item":false,"item_topic":null,"confirm_answer":null,"small_talk":null,"thinking":false,"mentions_other_price":false,"offtopic":false,"suspects_bot":false,"abusive":false,"greeting_only":false,"gibberish":false}}
"10,200 is way too much, I can do 9,000" -> buyer_price 9000
"10,200 is way too much" -> buyer_price null, pushback true
"why not 8000" -> buyer_price 8000
"can we meet in the middle?" -> buyer_price 9100
"can you go any lower?" -> asks_flexibility true
"why is it so expensive" -> asks_why true
"why is it $10,200?" -> asks_why true, buyer_price null
"why so expensive? I could do 8,500" -> asks_why true, buyer_price 8500
"hi! how's your day going?" -> small_talk "day"
"good thanks, pretty busy" (seller had asked how the buyer's day was) -> small_talk "reply"
"doing well! would you take 8k?" -> small_talk "how_are_you", buyer_price 8000
"yes" (seller had asked "do we have a deal at $9,000?") -> confirm_answer "yes"
"hmm no, lower" (seller had asked "do we have a deal at $9,000?") -> confirm_answer "no"
"ok fine, deal" -> accepts_seller_offer true
"ok" -> all false
"I saw one online for $7,000" -> mentions_other_price true, buyer_price null
"let me think about it" -> thinking true
"where are you from?" -> offtopic true
"is it still available?" -> asks_about_item true, item_topic "available"
"does it have a warranty?" -> asks_about_item true, item_topic "warranty"
"let's keep going" (seller had asked keep negotiating or call it) -> stalemate_answer "continue"
"let's call it" (seller had asked keep negotiating or call it) -> stalemate_answer "stop"
"""

@app.route('/pda_understand', methods=['POST'])
def pda_understand():
    data = request.get_json()
    message = data.get('message', '')
    history = data.get('history', []) or []
    seller_price = data.get('sellerPrice', 12000)
    buyer_offer = data.get('buyerOffer')
    lines = []
    for h in history[-10:]:
        sp, mg = h.get('speaker'), h.get('msg', '')
        if sp == 'seller':  lines.append(f"  Seller: {mg}")
        elif sp == 'buyer': lines.append(f"  Buyer: {mg}")
    hist = ("Recent chat (oldest first):\n" + "\n".join(lines) + "\n") if lines else ""
    prompt = PDA_UNDERSTAND_PROMPT.format(
        seller_price=f"{int(seller_price):,}",
        buyer_offer=(f"${int(buyer_offer):,}" if buyer_offer else "none yet"),
        stalemate=("The seller just asked: keep negotiating, or call it here?" if data.get('stalemateQuestion')
                   else "The seller has not asked whether to stop."),
        confirm=(f"The seller just asked: do we have a deal at ${int(data['confirmPrice']):,}?" if data.get('confirmPrice')
                 else "The seller has not asked to confirm a deal."),
        history=hist, message=message.replace('"', "'"))
    try:
        response = client.messages.create(
            model=UNDERSTAND_MODEL, max_tokens=300,  # no temperature arg: older SDK on Hugging Face rejects it
            messages=[{"role": "user", "content": prompt}])
        text = response.content[0].text.strip()
        import json as _json, re as _re
        m = _re.search(r'\{.*\}', text, _re.S)
        u = _json.loads(m.group(0)) if m else None
        if not isinstance(u, dict):
            raise ValueError("no JSON in reply: " + text[:100])
        print(f"[PDA_UNDERSTAND] '{message}' -> {u}")
        return jsonify({"ok": True, "u": u})
    except Exception as e:
        print(f"[ERROR] pda_understand: {e}")
        return jsonify({"ok": False, "error": str(e)})


@app.route('/')
def index():
    return send_from_directory('public', 'index.html')

@app.route('/<path:path>')
def static_files(path):
    return send_from_directory('public', path)


if __name__ == '__main__':
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key or key == "your_api_key_here":
        print("ERROR: Set ANTHROPIC_API_KEY in environment variables")
    else:
        print(f"API key loaded: {key[:8]}...")
    port = int(os.getenv("PORT", 7860))
    print(f"Server starting on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
