// A two-column paper in Typst, in the style of a physics letter.
#set document(title: "Your title", author: ("First Author", "Second Author"))
#set page(paper: "us-letter", margin: (x: 1.8cm, y: 2cm), columns: 2, numbering: "1")
#set text(font: "New Computer Modern", size: 10pt)
#set par(justify: true, first-line-indent: 1em, spacing: 0.65em)
#set heading(numbering: "I.")
#show heading: set text(size: 10pt)
#set math.equation(numbering: "(1)")

#place(top + center, scope: "parent", float: true)[
  #align(center)[
    #text(size: 14pt, weight: "bold")[Your title] \
    #v(4pt)
    First Author#super[1] and Second Author#super[2] \
    #text(size: 8.5pt)[#super[1]First Institution #h(1em) #super[2]Second Institution]
  ]
  #block(inset: (x: 3.5em, y: 6pt))[
    #set par(justify: true)
    One paragraph of about 150 words: the question, the approach, the main result with numbers, and why it matters.
  ]
]

= Introduction
Open with the problem. A nerve impulse is carried by ions that cross the membrane @hodgkin1952,
and its height depends on the sodium outside the cell @hodgkin1949.

= Model
Write the governing equation:
$ partial_t rho + nabla dot (rho bold(v)) = 0 . $ <eq:model>
Refer to it as @eq:model.

= Results
#figure(
  rect(width: 100%, height: 3cm, stroke: 0.5pt)[#align(center + horizon)[Figure]],
  caption: [What the figure shows.],
) <fig:main>
@fig:main shows the main result.

= Conclusions
Summarize what was found and what it opens up.

#bibliography("references.bib", style: "american-physics-society", title: none)
