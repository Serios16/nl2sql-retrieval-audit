"""
configs/filler_block.py — C5n's neutral block: the control for assumption 6(e).

6(e) asks whether C5-b's 18-record loss is a property of EXEMPLARS or of any ~1.1k-token
insertion at that position. C4R does not answer it: measured, C4R's text lands at 81.3% into
the prompt versus C5-b's 4.8%, perturbs retrieval on 53 of 55 questions versus 0, and its
prompt averaged 61 tokens SMALLER than C4's -- a substitution, not an insertion.

WHAT COUNTS AS INERT, and why it is not lorem ipsum and not schema text. No insertion is inert
in the absolute, so "inert" is defined versus the variable under test: exemplar-ness, meaning
worked examples with an imitable SQL shape. Lorem ipsum removes the SQL shape but is out of
distribution -- pseudo-Latin before a 32k schema reads as corrupted input, and a model that
turns cautious in response has changed behaviour for a reason unrelated to mass or position.
Repeated schema text is in distribution but carries schema information, which is the confound
C4R already has. What is left is coherent trade prose that states nothing about the data. The
precedent sits inside the block being replaced: a third of the exemplar block is already
`-- {teaches}` prose.

SIZE. 1,129 REAL provider tokens, measured with the provider's own tokenizer as the delta
between a rendered C5n prompt and the rendered C4 prompt, constant across questions -- the
same 1,129 the exemplar block costs (C5b minus C4 prompt_tokens, all 55 records). The cl100k
proxy the manifests record says 1,280 for this block and 1,079 for the exemplar block: it
OVER-estimates prose by 151 and UNDER-estimates SQL by 50. Sizing versus the proxy would have
missed by 200 tokens, which is why the expected value here comes from the provider.

The prose names no table, no column, and no fact about the data; it contains no SQL shape and
no instruction. tests/filler_block_checks.py asserts each of those.
"""

BLOCKS = [('How the trade is arranged',
  'Wine and spirits reach the people who drink them through a chain of independent businesses, '
  'and almost none of those businesses sell to the public. A house that makes something has to '
  'persuade an importer to carry it, the importer has to persuade a wholesaler, and the '
  'wholesaler has to persuade the bar or shop at the end of the line. Each link takes a margin '
  'and each link can decline. The consequence is that a drink can be excellent and still never '
  'appear anywhere, because it failed to convince one of three intermediaries who never tasted '
  'it in the same room. People in the business talk about this as the difference between '
  'making something and placing it, and they treat the second as the harder craft. Newcomers '
  'arrive expecting quality to be self-evident and spend their first year learning that it is '
  'a case like any other, put to busy people who have heard it before and who are being '
  'asked to give up shelf space they already have a use for.'),
 ('Why the calendar dominates everything',
  'Demand in this trade is not spread evenly through the year and nobody expects it to be. The '
  'last two months carry a share of annual volume that would look like an error in most '
  'industries, and the weeks after it are correspondingly quiet. Everything else bends around '
  'that shape. Buying decisions are taken months before the season they serve, stock is moved '
  'early because there is no warehouse space when it matters, and a delivery promised for the '
  'wrong week is worth less than one promised for the right week. Anyone who has worked a '
  'December in this trade will tell you that the year is really one long preparation followed '
  "by a short and unforgiving test. The odd effect of this is that the trade's memory is "
  'organised by season rather than by year. People will tell you what happened two autumns ago '
  'in considerable detail and struggle to place something from a quiet March, because nothing '
  'was at stake in March.'),
 ('The relationship is the asset',
  'Buyers change employers often and take their preferences with them. A seller who has spent '
  'three years earning the trust of one person can lose the account in a fortnight and win a '
  'different one somewhere else for the same reason. This makes the trade unusually personal '
  'for something that is, on paper, a matter of price and availability. Long lunches are not '
  'an indulgence in this business, they are how information moves. What a buyer is worried '
  'about, what they were promised by somebody else, what they will stock next spring '
  '— none of that arrives in writing, and the people who are good at this work know it before '
  'somebody has written it down. It also means the trade is bad at succession. When someone '
  'leaves, what they knew leaves with them, and whoever inherits the accounts inherits a list '
  'of businesses rather than a set of relationships. Everyone agrees this is a problem and '
  'very few have solved it, because the thing that would have to be written down is the part '
  'that resists being written down.'),
 ('Moving liquid is harder than moving most things',
  'Glass is heavy, it breaks, and what it holds is sensitive to heat and to being shaken. '
  'A pallet that spends an August afternoon on the wrong side of a loading bay can arrive '
  'technically intact and commercially worthless. Duty and paperwork differ at every border '
  'and the rules change without much warning. None of this is glamorous and all of it decides '
  'whether the business makes money, which is why the people who run logistics tend to be '
  'listened to more carefully than their job titles suggest. There is also the awkward fact '
  'that a case which never arrives and a case which arrives broken look identical on a '
  'spreadsheet and different to the person expecting it. The first is a failure of planning '
  'and the second is a failure of care, and the trade has learned the hard way that customers '
  'forgive one much more readily than the other.'),
 ('Tastings do work that nothing else does',
  "Somebody has to put the glass in the buyer's hand. No description substitutes for it, and "
  'everyone in the trade has watched a beautifully written sheet fail to sell something that '
  'sold itself in four seconds when it was finally poured. The gatherings built around this are '
  'expensive, awkward to organise and hard to justify to a finance department, and they keep '
  'happening because the alternative does not work. The return is real but it arrives late and '
  'in a form nobody can attribute cleanly, which is a familiar shape of argument in any '
  'business that depends on persuasion. The people who organise these events develop a '
  'particular kind of patience. They know that most of the room will forget what they poured '
  'within a week, that a handful will remember it for a season, and that one or two '
  'conversations will turn into something worth the whole expense.'),
 ('Planning for a future nobody can see',
  'Supply is decided long before demand is known. A harvest is what it is, a distillation '
  'takes the years it takes, and neither responds to a strong season. So the trade plans '
  'on forecasts that everybody knows are approximate, and the skill is less in predicting '
  'well than in staying able to change your mind cheaply. The businesses that survive a bad '
  'guess are usually not the ones that guessed better, they are the ones that left themselves '
  'somewhere to go. Experienced people are noticeably relaxed about being wrong and noticeably '
  'tense about being committed. This produces a culture that outsiders sometimes read as '
  'indecisive. It is not indecision so much as a learned preference for keeping options open '
  'at a small ongoing cost rather than closing them for a one-off saving, which is a '
  'reasonable way to behave in a business where the thing being sold took a great many years '
  'to make and '
  'cannot be made faster because somebody would like more of it.')]


def render_block(blocks=None):
    """The neutral block as it appears in the prompt. Fixed order, so the block is
    byte-identical for every question and its token cost is a constant -- mirroring
    configs/examples_block.py::render_block, which is the block it replaces."""
    bs = BLOCKS if blocks is None else blocks
    return "Background notes on the trade:\n\n" + "\n\n".join(f"{t}\n{b}" for t, b in bs)


if __name__ == "__main__":
    txt = render_block()
    print(f"{len(BLOCKS)} blocks, {len(txt)} chars")
    print(txt[:400] + "\n...")
