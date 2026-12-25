// A one-page abstract for a conference, meeting or workshop.
// Most meetings ask for one page or 250-300 words: check the call for abstracts, then trim.

// ---------------------------------------------------------------- authors and affiliations
// Each author lists the keys of their affiliations; set corresponding: true for the contact author.
#let affiliations = (
  phys: "Department of Physics, First University, 12 University Road, City 400001, Country",
  soft: "Laboratory of Soft Matter, Second Institute, 5 Research Park, City 560012, Country",
  bio: "Centre for Biophysics, Third University, 1 Campus Avenue, City 10115, Country",
)
#let authors = (
  (name: "First Author", affil: ("phys", "soft"), email: "first.author@example.org", corresponding: true),
  (name: "Second Author", affil: ("soft",)),
  (name: "Third Author", affil: ("phys", "bio")),
  (name: "Fourth Author", affil: ("bio",)),
)
#let title = [Your abstract title: say the finding, not just the topic]
#let keywords = ("neurons", "membrane currents", "excitability")

// ---------------------------------------------------------------- layout (no need to edit)
#set document(title: title, author: authors.map(a => a.name))
#set page(paper: "a4", margin: 2.2cm)
#set text(font: "New Computer Modern", size: 11pt)
#set par(justify: true, spacing: 0.9em)
#show link: set text(fill: blue.darken(30%))

#let used = ()
#for a in authors { for k in a.affil { if k not in used { used.push(k) } } }
#let num(k) = str(used.position(x => x == k) + 1)
#let contact = authors.find(a => a.at("corresponding", default: false))

#align(center)[
  #text(size: 15pt, weight: "bold", title)
  #v(0.4em)
  #authors.map(a => [#a.name#super[#a.affil.map(num).join(",")#if a.at("corresponding", default: false) [,\*]]]).join(", ", last: ", and ")
  #v(0.3em)
  #set text(size: 9.5pt)
  #for k in used [#super(num(k))#affiliations.at(k) \ ]
  #if contact != none [#super[\*]Corresponding author: #link("mailto:" + contact.email, contact.email)]
  #v(0.6em)
  #text(size: 10pt)[*Keywords:* #keywords.join("; ")]
  #v(0.4em)
]

// ---------------------------------------------------------------- the abstract
// Four moves: the question, what you did, what you found (with a number), why it matters.
State the question and why it matters. A nerve impulse is carried by ions that cross the membrane @hodgkin1952,
and its height depends on the sodium outside the cell @hodgkin1949.

Say what you did: the system, the model or experiment, and the method. For example, we simulate $N = 10^4$ neurons
with membrane capacitance $C$, leak conductance $g$ and noise of strength $sigma$,
$ C (d V_i) / (d t) = -g (V_i - E) + sum_j w_(i j) I_j (t) + sigma xi_i (t). $

Give the main result with a number, then why it matters and what it opens up.

// An optional figure: many meetings allow one. Delete it if yours does not.
#figure(
  // Replace the box with image("figures/your-figure.png", width: 55%)
  rect(width: 55%, height: 3.2cm, stroke: 0.5pt)[#align(center + horizon)[Figure goes here]],
  caption: text(size: 9.5pt)[One sentence on what the figure shows.],
)

// ---------------------------------------------------------------- references (keep to two or three)
#set text(size: 9.5pt)
#show heading: set text(size: 11pt)
#bibliography("references.bib", title: [References], style: "ieee")
