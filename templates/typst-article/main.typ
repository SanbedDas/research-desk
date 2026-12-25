// A general article in Typst. Typst compiles in a moment; see typst.app/docs for the language.
#set document(title: "Your title", author: "Your Name")
#set page(paper: "a4", margin: 2.5cm, numbering: "1")
#set text(font: "New Computer Modern", size: 11pt)
#set par(justify: true)
#set heading(numbering: "1.")
#set math.equation(numbering: "(1)")
#show link: set text(fill: blue.darken(30%))

#align(center)[
  #text(size: 17pt, weight: "bold")[Your title] \
  #v(4pt)
  Your Name \
  #text(size: 9.5pt)[Your Institution]
]

#block(inset: (x: 2em))[
  *Abstract.* One paragraph: the question, what you did, what you found, and why it matters.
]

= Introduction
State the question and why it matters. Resistant bacteria arise by chance before they meet a virus @luria1943,
as replica plating later showed directly @lederberg1952.

= Model
$ partial_t rho + nabla dot bold(J) = 0 . $ <eq:continuity>
@eq:continuity expresses conservation of mass.

= Results
#figure(
  // Replace the box with image("figures/your-figure.png", width: 80%)
  rect(width: 80%, height: 3.2cm, stroke: 0.5pt)[#align(center + horizon)[Figure goes here]],
  caption: [Describe what the figure shows and what the reader should notice.],
) <fig:example>
@fig:example shows the main result.

= Discussion
What the result means, its limits, and what comes next.

#bibliography("references.bib", style: "ieee")
