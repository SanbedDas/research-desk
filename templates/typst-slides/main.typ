// Slides in Typst: every = heading starts a new slide.
#set page(width: 25.4cm, height: 14.29cm, margin: (x: 1.6cm, y: 1.2cm), fill: rgb("#0f1626"),
  footer: context [#set text(size: 10pt, fill: luma(150)); Your Name #h(1fr) #counter(page).display()])
#set text(font: "New Computer Modern", size: 20pt, fill: white)
#show heading.where(level: 1): it => { pagebreak(weak: true); text(size: 28pt, fill: rgb("#7fb2ff"), it); v(0.4em) }
#show math.equation: set text(fill: white)

#align(center + horizon)[
  #text(size: 36pt, weight: "bold")[Talk title] \
  #v(0.6em)
  Your Name · Your Institution \
  #text(size: 14pt, fill: luma(170))[Conference, date]
]

= The question
- What is being asked
- Why it matters now

= The model
$ partial_t rho + nabla dot bold(J) = 0 $

= Results
#figure(rect(width: 70%, height: 5cm, stroke: white)[#align(center + horizon)[Figure]], caption: [What it shows.])

= Summary
- Main finding, with a number
- What comes next
