# 实体匹配标注辅助表

> 本表只用于辅助判断；**标注请填在 `eval/movie_eval_queue.csv` / `eval/person_eval_queue.csv` 的 `label` 列**。
> 取值：`same` / `different` / `uncertain`。看标题、年份、导演、演员、片长，不要参考规则判定。

## 一、电影匹配（100 对）

| # | 标题 A | 标题 B | 导演 A | 导演 B | 演员交并比 | 片长差 | 规则来源 |
|---|---|---|---|---|---:|---:|---|
| MV-001 | And the Band Played On [VHS] | And the Band Played On [VHS] | Roger Spottiswoode | Roger Spottiswoode | 0.0 | — | H-REVIEW-ACCEPT |
| MV-002 | The Big Store VHS | The Big Store VHS | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-003 | Bail Out [VHS] | Bail Out [VHS] | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-004 | Singin' in the Rain [VHS] | Singin' in the Rain [VHS] | — | — | 1.0 | — | A-MULTI-FEATURE |
| MV-005 | Joe Louis Story [VHS] | Joe Louis Story [VHS] | Robert Gordon | Robert Gordon | 0.0 | — | H-REVIEW-ACCEPT |
| MV-006 | The Day After Tomorrow [Region 2] | The Day After Tomorrow [Region 2] | Roland Emmerich | Roland Emmerich | 0.0 | — | H-REVIEW-ACCEPT |
| MV-007 | Vengeance Valley [VHS] | Vengeance Valley [VHS] | Richard Thorpe | Richard Thorpe | 0.0 | — | H-REVIEW-ACCEPT |
| MV-008 | Buffy the Vampire Slayer | Buffy the Vampire Slayer | Ben Affleck、Fran Rubel Kuzui | Ben Affleck、Fran Rubel Kuzui | 0.0 | — | H-REVIEW-ACCEPT |
| MV-009 | Narrow Margin | Narrow Margin | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-010 | Ring of Bright Water [VHS] | Ring of Bright Water [VHS] | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-011 | Alice VHS | Alice VHS | Gerry Malir、Various | Gerry Malir、Various | 0.0 | — | H-REVIEW-ACCEPT |
| MV-012 | The Chronicles of Riddick (Theatrical Widescreen Edition) | The Chronicles of Riddick (Theatrical Widescreen Edition) | — | — | 1.0 | 0 | A-MULTI-FEATURE |
| MV-013 | Creature from The Haunted Sea (1961)（1961） | Creature from The Haunted Sea (1961)（1961） | Roger Corman | Roger Corman | 0.667 | 19 | H-REVIEW-ACCEPT |
| MV-014 | Strawberry Shortcake - Meet Strawberry Shortcake | Strawberry Shortcake - Meet Strawberry Shortcake | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-015 | The Bourne Identity [VHS] | The Bourne Identity [VHS] | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-016 | Vengeance Valley [VHS] | Vengeance Valley [VHS] | Richard Thorpe | Richard Thorpe | 1.0 | 0 | A-MULTI-FEATURE |
| MV-017 | Singin' in the Rain [VHS] | Singin' in the Rain [VHS] | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-018 | The Art of Sensual Dance for Every Body VHS | The Art of Sensual Dance for Every Body VHS | Mike | Mike | 0.0 | 0 | A-MULTI-FEATURE |
| MV-019 | Kuch Kuch Hota Hai (Bollywood Movie / Indian Cinema / Hindi Film) [DVD] | Kuch Kuch Hota Hai (Bollywood Movie / Indian Cinema / Hindi Film) [DVD] | Karan Johar | Karan Johar | 0.143 | 0 | A-TITLE-RUNTIME |
| MV-020 | Mrs Dalloway [VHS] | Mrs Dalloway [VHS] | Marleen Gorris | Marleen Gorris | 0.429 | 0 | A-MULTI-FEATURE |
| MV-021 | Gossip [VHS] | Gossip [VHS] | Davis Guggenheim | Davis Guggenheim | 1.0 | — | A-MULTI-FEATURE |
| MV-022 | Contact (Widescreen Edition) [VHS] | Contact (Widescreen Edition) [VHS] | Robert Zemeckis | Robert Zemeckis | 0.0 | — | H-REVIEW-ACCEPT |
| MV-023 | Carolina Skeletons [VHS] | Carolina Skeletons [VHS] | John Erman | John Erman | 0.0 | — | H-REVIEW-ACCEPT |
| MV-024 | Black Hawk Down | Black Hawk Down | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-025 | White Zombie | White Zombie | Sinister Cinema | Sinister Cinema | 0.0 | — | H-REVIEW-ACCEPT |
| MV-026 | Cobra | Cobra | George P. Cosmatos | George P. Cosmatos | 0.8 | — | A-MULTI-FEATURE |
| MV-027 | The Borrowers [VHS] | The Borrowers [VHS] | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-028 | The Toxic Avenger [VHS] | The Toxic Avenger [VHS] | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-029 | The Mark of Zorro [VHS] | The Mark of Zorro [VHS] | Fred Niblo | Fred Niblo | 0.0 | — | H-REVIEW-ACCEPT |
| MV-030 | Sugar Valentine: Pimp's Tale [VHS] | Sugar Valentine: Pimp's Tale [VHS] | Jean-Claude La Marre | Jean-Claude La Marre | 0.0 | 0 | A-TITLE-RUNTIME-FUZZY |
| MV-031 | She Wore a Yellow Ribbon [VHS] | She Wore a Yellow Ribbon [VHS] | John Ford | John Ford | 0.667 | — | A-MULTI-FEATURE |
| MV-032 | The Thing [VHS] | The Thing [VHS] | John Carpenter | John Carpenter | 0.0 | — | H-REVIEW-ACCEPT |
| MV-033 | Candyman | Candyman | — | — | 0.667 | 0 | A-MULTI-FEATURE |
| MV-034 | Jack the Ripper (Special Edition) [Region 2] | Jack the Ripper (Special Edition) [Region 2] | — | — | 0.0 | — | H-REVIEW-ACCEPT |
| MV-035 | Absolution [VHS] | Absolution [VHS] | Anthony Page、Mario | Anthony Page、Mario | 0.0 | 1 | A-TITLE-RUNTIME |
| MV-036 | Margin for Murder [VHS] | Profile for Murder [VHS] | — | — | 0.0 | — | R-WEAK |
| MV-037 | Woo [VHS] | Woo (DVD) | Daisy von Scherler Mayer | Daisy V.S. Mayer | 0.25 | 4 | R-DIRECTOR |
| MV-038 | Star Trek - The Original Series, Episode 11: Dagger of the Mind VHS | Star Trek - The Original Series, Episode 11: Dagger of the Mind VHS | Gabrielle、Kenneth | Gabrielle、Kenneth | 1.0 | — | R-WEAK |
| MV-039 | Psycho (1960)（1960） | Psycho (1960)（1960） | — | — | 0.0 | — | R-YEAR-CONFLICT |
| MV-040 | The Story of Qiu Ju [VHS] | The Story of O [VHS] | — | — | 0.0 | — | R-WEAK |
| MV-041 | Star Trek - The Original Series, Episode 11: Dagger of the Mind VHS | Star Trek - The Original Series, Episode 11: Dagger of the Mind VHS | Gabrielle、Kenneth | Gabrielle、Kenneth | 1.0 | — | R-WEAK |
| MV-042 | The Beverly Hillbillies | The Beverly Hillbillies | — | — | 0.5 | 162 | R-RUNTIME |
| MV-043 | They Live [VHS] | They [VHS] | — | Robert Harmon | 0.0 | — | R-WEAK |
| MV-044 | Thomas & Friends - 10 Years of Thomas and Friends (w/Train) | Thomas & Friends: 10 Years of Thomas & Friends | David Mitton | David Mitton | 0.0 | 0 | R-WEAK |
| MV-045 | Psycho 2 | Psycho (1960)（1960） | — | — | 0.0 | — | R-WEAK |
| MV-046 | The Waltons: Season 3 | Waltons: Season 1 | — | — | 1.0 | 1224 | R-RUNTIME |
| MV-047 | Star Trek - The Original Series, Episode 11: Dagger of the Mind VHS | Star Trek - The Original Series, Episode 11: Dagger of the Mind VHS | Gabrielle、Kenneth | Gabrielle、Kenneth | 1.0 | — | R-WEAK |
| MV-048 | The Chronicles of Riddick (Theatrical Widescreen Edition) | The Chronicles of Riddick - Unrated Director's Cut | — | — | 1.0 | 15 | R-WEAK |
| MV-049 | Hunchback of Notre Dame [VHS] | The Hunchback of Notre Dame | — | Wallace Worsley | 0.0 | — | R-WEAK |
| MV-050 | Learn to Play Iron Maiden Guitar Techniques | Learn To Play The Ventures Guitar Techniques | — | — | 0.0 | 74 | R-RUNTIME |
| MV-051 | Vol. 4-Final | Vol. 4-Final | — | — | 0.0 | — | R-WEAK |
| MV-052 | Fraggle Rock, Vol. 2 - Scared Silly [VHS] | Fraggle Rock, Vol. 2 - Scared Silly [VHS] | — | — | 0.0 | — | R-WEAK |
| MV-053 | Friends - The Complete Second Season [VHS] | Soap - The Complete Second Season | — | — | 0.0 | — | R-WEAK |
| MV-054 | Phantom of the Opera | Phantom of the Cave | — | — | 0.0 | — | R-WEAK |
| MV-055 | After the Promise [VHS] | After the Warming [VHS] | — | Mike Slee | 0.0 | — | R-WEAK |
| MV-056 | Murder In The Clouds | Murder In The Museum | Arthur Pierson、D. Ross Lederman | Sinister Cinema | 0.0 | 5 | R-DIRECTOR |
| MV-057 | The American Civil War | The American Civil War | History | — | 0.0 | 1404 | R-RUNTIME |
| MV-058 | After the Promise [VHS] | After the Warming [VHS] | — | Mike Slee | 0.0 | — | R-WEAK |
| MV-059 | War Crimes [DVD] | Street Crimes [DVD] | Michael G. Thomas、Nick S. Thomas | — | 0.0 | 12 | R-WEAK |
| MV-060 | Shadow of Doubt | Shadow of a Doubt | Randal Kleiser | — | 0.0 | — | H-REVIEW-REJECT |
| MV-061 | Midnight Cowboy [VHS] | Midnight [VHS] | John Schlesinger | — | 0.0 | — | R-WEAK |
| MV-062 | Chariots of Fire | Hooves of Fire [VHS] | — | — | 0.0 | — | R-WEAK |
| MV-063 | The Story of Adele H. [VHS] | The Story of O [VHS] | — | — | 0.0 | — | R-WEAK |
| MV-064 | Reggae Jammin', Vol. 1: 1998 | Reggae Jammin', Vol. 2 | — | — | 0.0 | — | R-WEAK |
| MV-065 | ER: The Complete Seasons 1-9 [DVD] | ER: The Complete Seasons 1-9 [DVD] | George | George | 0.0 | — | R-WEAK |
| MV-066 | Swiss Family Robinson [VHS] | New Swiss Family Robinson | — | — | 0.0 | — | R-WEAK |
| MV-067 | The Chronicles of Riddick (Theatrical Widescreen Edition) | The Chronicles of Riddick - Unrated Director's Cut | — | — | 1.0 | 15 | R-WEAK |
| MV-068 | Abilene Town | Abilene Town | Edward L. Marin | Edwin L. Marin | 1.0 | 1 | R-DIRECTOR |
| MV-069 | Adventures of Ozzie and Harriet. Vol 9 | The Adventures of Ozzie and Harriet, Volume 1 | Harriet | — | 0.0 | 52 | R-RUNTIME |
| MV-070 | Dragon Ball Z Kai: Season 1 | Dragon Ball Z Kai: Season 1 | Christopher R. Sabat、Colleen Clinkenbeard | Christopher R. Sabat、Colleen Clinkenbeard | 0.167 | 25 | R-DIRECTOR |
| MV-071 | The Whispering Shadow [VHS] | The Whispering Shadow | — | Al herman、Colbert Clark | 0.0 | — | M-CLUSTER-CONFLICT |
| MV-072 | Moses | Moses [VHS] | — | — | 0.0 | — | M-PARTIAL |
| MV-073 | The Mask of Zorro | The Mark of Zorro [VHS] | Antonio Banderas、Martin Campbell | Fred Niblo | 0.0 | — | M-CLUSTER-CONFLICT |
| MV-074 | Tora! Tora! Tora! [VHS] | Tora! Tora! Tora! [VHS] | — | Kinji Fukasaku、Richard Fleischer | 0.0 | — | M-CLUSTER-CONFLICT |
| MV-075 | Cobra | Cobra | George P. Cosmatos | George P. Cosmatos | 0.0 | — | M-PARTIAL |
| MV-076 | Death of a Centerfold | Death of a Centerfold | — | Gabrielle Beaumont | 0.0 | — | M-PARTIAL |
| MV-077 | Three Men And A Little Lady | Three Men & A Little Lady | Adam Greenberg、Emile Ardolino | Emile Ardolino | 1.0 | — | M-CLUSTER-CONFLICT |
| MV-078 | Held for Ransom | Held for Ransom [DVD] | — | Lee Stanley | 0.0 | — | M-PARTIAL |
| MV-079 | Das Boot | Das Boot (Director's Cut) | — | Wolfgang Petersen | 0.0 | — | M-PARTIAL |
| MV-080 | Chino [VHS] | Chino [VHS] | Duilio Coletti、John Sturges | Duilio Coletti、John Sturges | 1.0 | — | M-CLUSTER-CONFLICT |
| MV-081 | Antz | Antz | — | Eric Darnell、Tim Johnson | 0.0 | — | M-CLUSTER-CONFLICT |
| MV-082 | Whatever Happened to Aunt Alice? VHS | What Ever Happened to Aunt Alice? [DVD] | — | Bernard Girard、Lee H. Katzin | 0.0 | — | M-CLUSTER-CONFLICT |
| MV-083 | Dracula Rising | Dracula Rising | — | Fred Gallo | 0.0 | — | M-PARTIAL |
| MV-084 | Cyrano De Bergerac [VHS] | Cyrano de Bergerac (Broadway Theatre Archive) | Michael Gordon | Bruce Franchini、William Ball | 0.0 | — | M-CLUSTER-CONFLICT |
| MV-085 | The Human Face VHS | The Human Face [DVD] | — | David Stewart、James Erskine | 0.0 | — | M-CLUSTER-CONFLICT |
| MV-086 | Earn An Income By Publishing Your Own Printed And Mailed Newsletter... Even If You Live On A Remote Island With Only Internet Access To The Outside World! | Earn An Income By Publishing Your Own Printed And Mailed Newsletter... Even If You Live On A Remote Island With Only Internet Access To The Outside World! | — | — | — | — | same_title_different_movie |
| MV-087 | Antz | Antz | — | — | — | — | same_title_different_movie |
| MV-088 | Moses | Moses [VHS] | — | — | — | — | same_title_different_movie |
| MV-089 | The American Civil War | The American Civil War | History | History | — | — | same_title_different_movie |
| MV-090 | Cyrano de Bergerac (Broadway Theatre Archive) | Cyrano De Bergerac [VHS] | Bruce Franchini、William Ball | Michael Gordon | — | — | same_title_different_movie |
| MV-091 | Chino [VHS] | Chino [VHS] | Duilio Coletti、John Sturges | Duilio Coletti、John Sturges | — | — | same_title_different_movie |
| MV-092 | Das Boot | Das Boot (Director's Cut) | — | Wolfgang Petersen | — | — | same_title_different_movie |
| MV-093 | Kingdom of Heaven (2-Disc Full-Screen Edition) | Kingdom of Heaven: Director's Cut (Four-Disc Special Edition) | Ridley Scott | Ridley Scott | — | — | same_title_different_movie |
| MV-094 | .hack//SIGN - Uncovered (Vol. 5) [DVD] | .hack//SIGN - Uncovered (Vol. 5) [DVD] | — | — | — | — | same_title_different_movie |
| MV-095 | I.Q. [VHS] | I.Q. [VHS] | — | — | — | — | same_title_different_movie |
| MV-096 | Elektra [VHS] | Elektra | — | — | — | — | same_title_different_movie |
| MV-097 | Abilene Town | Abilene Town | Edward L. Marin | Edward L. Marin | — | — | same_title_different_movie |
| MV-098 | Wag the Dog (New Line Platinum Series) (1997)（1997） | Wag the Dog | — | — | — | — | same_title_different_movie |
| MV-099 | Halloween II (Unrated) | Halloween II (1981) [Blu-ray]（1981） | — | Rick Rosenthal | — | — | same_title_different_movie |
| MV-100 | Black Narcissus [VHS] | Black Narcissus (The Criterion Collection) [Blu-ray] | — | Emeric Pressburger、Michael Powell | — | — | same_title_different_movie |

## 二、人物匹配（100 对）

| # | 姓名 A | 姓名 B | 原始署名 A | 原始署名 B | 作品数 A/B | 共同作品 | 提示 |
|---|---|---|---|---|---:|---:|---|
| PS-001 | scott | t j scott | Scott | T.J. Scott | 2/1 | 0 | surname_or_initial_candidate |
| PS-002 | robert m young | robert young | Robert M. Young | Robert Young | 1/1 | 0 | surname_or_initial_candidate |
| PS-003 | bruce humberstone | h bruce humberstone | Bruce Humberstone | H. Bruce Humberstone | 1/2 | 0 | surname_or_initial_candidate |
| PS-004 | robert | robert n | Robert | Robert N. | 9/1 | 0 | surname_or_initial_candidate |
| PS-005 | b t | e | B t | E-40 | 1/1 | 0 | surname_or_initial_candidate |
| PS-006 | b t | m s | B t | M.S. | 1/1 | 0 | surname_or_initial_candidate |
| PS-007 | b t | n a | B t | n/a | 1/18 | 0 | surname_or_initial_candidate |
| PS-008 | b t | o b | B t | O.B. | 1/1 | 0 | surname_or_initial_candidate |
| PS-009 | b t | r | B t | R. | 1/1 | 0 | surname_or_initial_candidate |
| PS-010 | b t | v k | B t | V.K. | 1/1 | 0 | surname_or_initial_candidate |
| PS-011 | b t | y | B t | Y. | 1/1 | 0 | surname_or_initial_candidate |
| PS-012 | e | m s | E-40 | M.S. | 1/1 | 0 | surname_or_initial_candidate |
| PS-013 | e | n a | E-40 | n/a | 1/18 | 0 | surname_or_initial_candidate |
| PS-014 | e | o b | E-40 | O.B. | 1/1 | 0 | surname_or_initial_candidate |
| PS-015 | e | r | E-40 | R. | 1/1 | 0 | surname_or_initial_candidate |
| PS-016 | e | v k | E-40 | V.K. | 1/1 | 0 | surname_or_initial_candidate |
| PS-017 | e | y | E-40 | Y. | 1/1 | 0 | surname_or_initial_candidate |
| PS-018 | m s | n a | M.S. | n/a | 1/18 | 0 | surname_or_initial_candidate |
| PS-019 | m s | o b | M.S. | O.B. | 1/1 | 0 | surname_or_initial_candidate |
| PS-020 | m s | r | M.S. | R. | 1/1 | 0 | surname_or_initial_candidate |
| PS-021 | m s | v k | M.S. | V.K. | 1/1 | 0 | surname_or_initial_candidate |
| PS-022 | m s | y | M.S. | Y. | 1/1 | 0 | surname_or_initial_candidate |
| PS-023 | n a | o b | n/a | O.B. | 18/1 | 0 | surname_or_initial_candidate |
| PS-024 | n a | r | n/a | R. | 18/1 | 0 | surname_or_initial_candidate |
| PS-025 | n a | v k | n/a | V.K. | 18/1 | 0 | surname_or_initial_candidate |
| PS-026 | n a | y | n/a | Y. | 18/1 | 0 | surname_or_initial_candidate |
| PS-027 | o b | r | O.B. | R. | 1/1 | 0 | surname_or_initial_candidate |
| PS-028 | o b | v k | O.B. | V.K. | 1/1 | 0 | surname_or_initial_candidate |
| PS-029 | o b | y | O.B. | Y. | 1/1 | 0 | surname_or_initial_candidate |
| PS-030 | r | v k | R. | V.K. | 1/1 | 0 | surname_or_initial_candidate |
| PS-031 | r | y | R. | Y. | 1/1 | 0 | surname_or_initial_candidate |
| PS-032 | v k | y | V.K. | Y. | 1/1 | 0 | surname_or_initial_candidate |
| PS-033 | mark l lester | mark lester | Mark L. Lester | Mark Lester | 1/1 | 0 | surname_or_initial_candidate |
| PS-034 | mark | mark s | Mark | Mark S. | 2/1 | 0 | surname_or_initial_candidate |
| PS-035 | debi a monahan | debi monahan | Debi A. Monahan | Debi Monahan | 2/1 | 1 | surname_or_initial_candidate |
| PS-036 | eugene | eugene h | Eugene | Eugene H. | 1/1 | 0 | surname_or_initial_candidate |
| PS-037 | andrew mclaglen | andrew v mclaglen | Andrew McLaglen | Andrew V. McLaglen | 1/1 | 0 | surname_or_initial_candidate |
| PS-038 | eric p sherman | eric sherman | Eric P Sherman | Eric Sherman | 1/1 | 0 | surname_or_initial_candidate |
| PS-039 | dwight h little | dwight little | Dwight H. Little | Dwight Little | 1/1 | 0 | surname_or_initial_candidate |
| PS-040 | john avildsen | john g avildsen | John Avildsen | John G. Avildsen | 0/1 | 0 | surname_or_initial_candidate |
| PS-041 | brendon carter | brendon j carter | Brendon Carter | Brendon J. Carter | 1/1 | 0 | surname_or_initial_candidate |
| PS-042 | michael | michael c | Michael | Michael C. | 7/1 | 0 | surname_or_initial_candidate |
| PS-043 | chris | chris d | Chris | Chris D. | 3/1 | 0 | surname_or_initial_candidate |
| PS-044 | johnny | johnny a | Johnny | Johnny A | 1/1 | 0 | surname_or_initial_candidate |
| PS-045 | william a wellman | william wellman | William A. Wellman | William Wellman | 1/1 | 0 | surname_or_initial_candidate |
| PS-046 | a edward sutherland | edward sutherland | A. Edward Sutherland | Edward Sutherland | 1/1 | 0 | surname_or_initial_candidate |
| PS-047 | maggie | maggie q | Maggie | Maggie Q | 1/1 | 0 | surname_or_initial_candidate |
| PS-048 | leslie sansone | leslie sansone d t | Leslie Sansone | Leslie Sansone D T | 2/1 | 1 | surname_or_initial_candidate |
| PS-049 | christopher r sabat | christopher sabat | Christopher R. Sabat | Christopher Sabat | 1/1 | 1 | surname_or_initial_candidate |
| PS-050 | Kiefer Sutherland | Natalie Sutherland | Kiefer Sutherland | Natalie Sutherland | —/— | 0 | same_surname_no_shared_evidence |
| PS-051 | Aubrey O'Day | Nell O'Day | Aubrey O'Day | Nell O'Day | —/— | 0 | same_surname_no_shared_evidence |
| PS-052 | Christine Parker | Eleanor Parker | Christine Parker | Eleanor Parker | —/— | 0 | same_surname_no_shared_evidence |
| PS-053 | David Ray Griffin | Katie Griffin | David Ray Griffin | Katie Griffin | —/— | 0 | same_surname_no_shared_evidence |
| PS-054 | Amber Marshall | George Marshall | Amber Marshall | George Marshall | —/— | 0 | same_surname_no_shared_evidence |
| PS-055 | Robert F. Hughes | Wendy Hughes | Robert F. Hughes | Wendy Hughes | —/— | 0 | same_surname_no_shared_evidence |
| PS-056 | Adam Cheng | Pei-pei Cheng | Adam Cheng | Pei-pei Cheng | —/— | 0 | same_surname_no_shared_evidence |
| PS-057 | Diana Krall | L. Brandon Krall | Diana Krall | L. Brandon Krall | —/— | 0 | same_surname_no_shared_evidence |
| PS-058 | Marcelo Alvarez | Miguel A. Alvarez | Marcelo Alvarez | Miguel A. Alvarez | —/— | 0 | same_surname_no_shared_evidence |
| PS-059 | Liam Gallagher | Noel Gallagher | Liam Gallagher | Noel Gallagher | —/— | 0 | same_surname_no_shared_evidence |
| PS-060 | John Carson | Johnny Carson | John Carson | Johnny Carson | —/— | 0 | same_surname_no_shared_evidence |
| PS-061 | Chris Klein | Spencer Klein | Chris Klein | Spencer Klein | —/— | 0 | same_surname_no_shared_evidence |
| PS-062 | Paul Jones | Peter Jones | Paul Jones | Peter Jones | —/— | 0 | same_surname_no_shared_evidence |
| PS-063 | Alexis Miller | G. Wayne Miller | Alexis Miller | G. Wayne Miller | —/— | 0 | same_surname_no_shared_evidence |
| PS-064 | Paul Douglas | Tim Douglas | Paul Douglas | Tim Douglas | —/— | 0 | same_surname_no_shared_evidence |
| PS-065 | Dan and Dave Garcia | Dan Garcia | Dan and Dave Garcia | Dan Garcia | —/— | 0 | same_surname_no_shared_evidence |
| PS-066 | Antonio Aguilar | Luis Aguilar | Antonio Aguilar | Luis Aguilar | —/— | 0 | same_surname_no_shared_evidence |
| PS-067 | Douglas Stanley | Lee Stanley | Douglas Stanley | Lee Stanley | —/— | 0 | same_surname_no_shared_evidence |
| PS-068 | Sin Silva | Tom Silva | Sin Silva | Tom Silva | —/— | 0 | same_surname_no_shared_evidence |
| PS-069 | B�rbara Mori | Barbara Mori | B�rbara Mori | Barbara Mori | —/— | 0 | same_surname_no_shared_evidence |
| PS-070 | John Hays | Robert Hays | John Hays | Robert Hays | —/— | 0 | same_surname_no_shared_evidence |
| PS-071 | Dave Chappelle | Joe Chappelle | Dave Chappelle | Joe Chappelle | —/— | 0 | same_surname_no_shared_evidence |
| PS-072 | Reality Films | Sender Films | Reality Films | Sender Films | —/— | 0 | same_surname_no_shared_evidence |
| PS-073 | Patricia Heaton | Tom Heaton | Patricia Heaton | Tom Heaton | —/— | 0 | same_surname_no_shared_evidence |
| PS-074 | Martin Dennis | Oliver Dennis | Martin Dennis | Oliver Dennis | —/— | 0 | same_surname_no_shared_evidence |
| PS-075 | Brandt Curtis | by Jamie Lee Curtis | Brandt Curtis | by Jamie Lee Curtis | —/— | 0 | same_surname_no_shared_evidence |
| PS-076 | Joel Hodgson | Katrina Hodgson | Joel Hodgson | Katrina Hodgson | —/— | 0 | same_surname_no_shared_evidence |
| PS-077 | Tom Kenny | Yvonne Kenny | Tom Kenny | Yvonne Kenny | —/— | 0 | same_surname_no_shared_evidence |
| PS-078 | Elizabeth Taylor | Jack Taylor | Elizabeth Taylor | Jack Taylor | —/— | 0 | same_surname_no_shared_evidence |
| PS-079 | Joe Wright | Mack Wright | Joe Wright | Mack Wright | —/— | 0 | same_surname_no_shared_evidence |
| PS-080 | Fardeen Khan | Irrfan Khan | Fardeen Khan | Irrfan Khan | —/— | 0 | same_surname_no_shared_evidence |
| PS-081 | Oliver Stone | Ron Stone | Oliver Stone | Ron Stone | —/— | 0 | same_surname_no_shared_evidence |
| PS-082 | Brian Boyer | Charles Boyer | Brian Boyer | Charles Boyer | —/— | 0 | same_surname_no_shared_evidence |
| PS-083 | Jake T. Austin | Steve Austin | Jake T. Austin | Steve Austin | —/— | 0 | same_surname_no_shared_evidence |
| PS-084 | John McCarthy | Justin McCarthy | John McCarthy | Justin McCarthy | —/— | 0 | same_surname_no_shared_evidence |
| PS-085 | Candi Carter | Jim Carter | Candi Carter | Jim Carter | —/— | 0 | same_surname_no_shared_evidence |
| PS-086 | Kenneth O. Johnson | Neil Johnson | Kenneth O. Johnson | Neil Johnson | —/— | 0 | same_surname_no_shared_evidence |
| PS-087 | Professor David Lee | Robbie Lee | Professor David Lee | Robbie Lee | —/— | 0 | same_surname_no_shared_evidence |
| PS-088 | Rob Wallis | Robert Wallis | Rob Wallis | Robert Wallis | —/— | 0 | same_surname_no_shared_evidence |
| PS-089 | Jill Baker | Joe Don Baker | Jill Baker | Joe Don Baker | —/— | 0 | same_surname_no_shared_evidence |
| PS-090 | by Brad Wright | Chely Wright | by Brad Wright | Chely Wright | —/— | 0 | same_surname_no_shared_evidence |
| PS-091 | Charles Boyer | John Boyer | Charles Boyer | John Boyer | —/— | 0 | same_surname_no_shared_evidence |
| PS-092 | Mod Squad | Samba Squad | Mod Squad | Samba Squad | —/— | 0 | same_surname_no_shared_evidence |
| PS-093 | Harry Connick Jr. | Joy N. Houck Jr. | Harry Connick Jr. | Joy N. Houck Jr. | —/— | 0 | same_surname_no_shared_evidence |
| PS-094 | Maximilian Schell | Maximillian Schell | Maximilian Schell | Maximillian Schell | —/— | 0 | same_surname_no_shared_evidence |
| PS-095 | Audra McDonald | Christopher McDonald | Audra McDonald | Christopher McDonald | —/— | 0 | same_surname_no_shared_evidence |
| PS-096 | Debbie Reynolds | Mike Reynolds | Debbie Reynolds | Mike Reynolds | —/— | 0 | same_surname_no_shared_evidence |
| PS-097 | Dale Robertson | Steven Robertson | Dale Robertson | Steven Robertson | —/— | 0 | same_surname_no_shared_evidence |
| PS-098 | Bill Murray | Chad Michael Murray | Bill Murray | Chad Michael Murray | —/— | 0 | same_surname_no_shared_evidence |
| PS-099 | Rothaford Gray | Sally Gray | Rothaford Gray | Sally Gray | —/— | 0 | same_surname_no_shared_evidence |
| PS-100 | Lewis D. Collins | Melissa Collins | Lewis D. Collins | Melissa Collins | —/— | 0 | same_surname_no_shared_evidence |

## 三、标完后

```
.venv\Scripts\python.exe crawler\evaluate_entity_matching.py
```
