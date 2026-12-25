// A thesis or long report in Typst. Put each chapter in its own file and #include it below.
#set document(title: "Thesis title", author: "Your Name")
#set page(paper: "a4", margin: (inside: 3cm, outside: 2.5cm, y: 2.5cm))
#set text(font: "New Computer Modern", size: 11.5pt)
#set par(justify: true, leading: 0.7em)
#set heading(numbering: "1.1")
#set math.equation(numbering: n => numbering("(1.1)", counter(heading).get().first(), n))
#show heading.where(level: 1): it => { pagebreak(weak: true); v(2cm); text(size: 22pt, it); v(1cm) }

// title page
#align(center + horizon)[
  #text(size: 24pt, weight: "bold")[Thesis title] \
  #v(1cm)
  #text(size: 14pt)[Your Name] \
  #v(2cm)
  A thesis submitted for the degree of Doctor of Philosophy \
  Your Department, Your University \
  #v(1cm)
  #datetime.today().display("[month repr:long] [year]")
]
#pagebreak()

#set page(numbering: "i")
#counter(page).update(1)
#heading(numbering: none, outlined: false)[Abstract]
What the thesis asks, how, and what it finds.

#outline(depth: 2)

#set page(numbering: "1")
#counter(page).update(1)

= Introduction
The background and the question @hodgkin1952.

= Methods
How the work was done.

= Results
What was found, with numbers @hodgkin1949.

= Conclusions
What it means and what comes next.

#bibliography("references.bib", style: "ieee")
