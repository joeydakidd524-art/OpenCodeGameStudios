# Analyst desk - ideas and constraints

## Shipped
- **Analyst desk** replaces the plain coach card in Foresight: real ESPN wire
  headlines for the player/team, with the analyst's name tagged when the wire
  text actually mentions one (Schefter, Stephen A. Smith, Woj, Windhorst,
  Shams, Perkins, Redick, Burke, Broussard, Orlovsky...).
- A clearly separated **AMGPICKZ read** line keeps the local median-based verdict.
- Honest labels: "ESPN wire · 12m ago" and "Headlines from ESPN - shown as
  published, not reworded".

## Hard rule
Never invent quotes. Analyst lines are only shown when they are real wire text
that mentions the analyst. Paraphrasing a real person's words as a quote is
both dishonest and a legal risk.

## Ideas to build next
1. **Analyst pages** - tap the analyst tag to see every recent wire line that
   mentions them (from the stored news cache).
2. **Debate meter** - count how many wire lines lean over vs under for a
   player and show a small balance bar.
3. **Quote rotation** - cycle the desk quotes every few seconds with a fade,
   like a broadcast ticker.
4. **Share a quote** - card-share a wire line (with its URL) into chat.
5. **Podcast/RSS feeds** - ESPN show feeds are text summaries; only add if a
   licensed transcript source exists.
6. **Paid data** - a proper analyst feed (or StatMuse-style API with a key)
   could slot behind the existing BYO-key settings field.

## Data reality
ESPN's public news API gives headline + description + link, not verbatim
broadcast quotes. Anything closer to a direct quote needs a licensed feed.
