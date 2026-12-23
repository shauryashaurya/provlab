# PROV lab

[Code, data and provenance](COURSE.md) adds 16 tutorials, 124 questions and a graded workload exercise. Open **All tutorials** or use `#course`.

Exploring the W3C PROV ontology (PROV-O).

[Discover rewrites](DISCOVERY.md) contains 20 lessons on finding, checking and measuring rewrites. It supports editable Substrait plans and a separate, restricted loop example.
It compares discovery using JavaScript, RDF and RDF with PROV. Open `#discover` in the app.
                                       
We use it to look at data lineage, code as a graph, find avenues of optimization.     
                     
                     
                					 
                                       
| What Do We Do?        | Temme More                                                                                                                                                          | Tech                                                |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------- |
| 0 Foundations         | 14 lessons that rebuild one W3C example statement by statement, then cover inference, versions, qualification and all 133 terms in teaching order                   | JS reasoner (src/lib/reasoner.js)                   |
| 1 Querying            | SPARQL over the PROV-O specification's running example (eg16 journalism files)                                                                                      | oxigraph (WebAssembly), loaded only from tier 1 on  |
| 2 Auditing            | the extended crime-file example: versions, quotations, bundles, and the modelling errors in the official files                                                      | oxigraph + reasoner                                 |
| 5 Data lineage        | 10 lessons on table, column and row-level lineage in a real Spark pipeline, ending in a FLOAT to DECIMAL impact report                                              | oxigraph + reasoner, captured Spark runs            |
| 6 Code as a graph     | 12 lessons modeling one pipeline from source to plans to runtime, with evidence levels, contracts and design invariants                                             | oxigraph + reasoner, captured Spark and Polars runs |
| 7 Code optimization   | 11 lessons on deciding whether a rewrite really helps, from captured Spark 4.3 runs on generated TPC-H data                                                         | oxigraph + reasoner                                 |
| 16 Optimize with PROV | 15 lessons: model a Python function as PROV, find waste, and prove or refute each rewrite with Z3 without running it; a separate audit executes the code afterwards | oxigraph + reasoner, captured Z3 proofs             |
                                                
                                                
                                                
                                                
                                                
                                                
                                                
                                                
                                                
                                                
                                                
                                                
                                                
© Shaurya Agarwal
