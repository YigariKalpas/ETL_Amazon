# 人工复核清单（评价集标签确认）

> 用途：确认 `eval/movie_eval_queue.csv` / `eval/person_eval_queue.csv` 的 `label`。
> 只需关注本表列出的条目；确认后把对应行的 label 改成 `same` / `different` / `uncertain` 即可。

## 一、电影：不确定（uncertain）

| # | 标题 A | 标题 B | 导演 A | 导演 B | 规则 | 当前 |
|---|---|---|---|---|---|---|
| MV-013 | Creature from The Haunted Sea (1961)（1961） | Creature from The Haunted Sea (1961)（1961） | Roger Corman | Roger Corman | H-REVIEW-ACCEPT | uncertain |
| MV-036 | Margin for Murder [VHS] | Profile for Murder [VHS] | — | — | R-WEAK | uncertain |
| MV-040 | The Story of Qiu Ju [VHS] | The Story of O [VHS] | — | — | R-WEAK | uncertain |
| MV-042 | The Beverly Hillbillies | The Beverly Hillbillies | — | — | R-RUNTIME | uncertain |
| MV-043 | They Live [VHS] | They [VHS] | — | Robert Harmon | R-WEAK | uncertain |
| MV-045 | Psycho 2 | Psycho (1960)（1960） | — | — | R-WEAK | uncertain |
| MV-046 | The Waltons: Season 3 | Waltons: Season 1 | — | — | R-RUNTIME | uncertain |
| MV-048 | The Chronicles of Riddick (Theatrical Widescreen Edition) | The Chronicles of Riddick - Unrated Director's Cut | — | — | R-WEAK | uncertain |
| MV-049 | Hunchback of Notre Dame [VHS] | The Hunchback of Notre Dame | — | Wallace Worsley | R-WEAK | uncertain |
| MV-050 | Learn to Play Iron Maiden Guitar Techniques | Learn To Play The Ventures Guitar Techniques | — | — | R-RUNTIME | uncertain |
| MV-053 | Friends - The Complete Second Season [VHS] | Soap - The Complete Second Season | — | — | R-WEAK | uncertain |
| MV-054 | Phantom of the Opera | Phantom of the Cave | — | — | R-WEAK | uncertain |
| MV-055 | After the Promise [VHS] | After the Warming [VHS] | — | Mike Slee | R-WEAK | uncertain |
| MV-057 | The American Civil War | The American Civil War | History | — | R-RUNTIME | uncertain |
| MV-058 | After the Promise [VHS] | After the Warming [VHS] | — | Mike Slee | R-WEAK | uncertain |
| MV-059 | War Crimes [DVD] | Street Crimes [DVD] | Michael G. Thomas、Nick S. Thomas | — | R-WEAK | uncertain |
| MV-060 | Shadow of Doubt | Shadow of a Doubt | Randal Kleiser | — | H-REVIEW-REJECT | uncertain |
| MV-061 | Midnight Cowboy [VHS] | Midnight [VHS] | John Schlesinger | — | R-WEAK | uncertain |
| MV-062 | Chariots of Fire | Hooves of Fire [VHS] | — | — | R-WEAK | uncertain |
| MV-063 | The Story of Adele H. [VHS] | The Story of O [VHS] | — | — | R-WEAK | uncertain |
| MV-064 | Reggae Jammin', Vol. 1: 1998 | Reggae Jammin', Vol. 2 | — | — | R-WEAK | uncertain |
| MV-066 | Swiss Family Robinson [VHS] | New Swiss Family Robinson | — | — | R-WEAK | uncertain |
| MV-067 | The Chronicles of Riddick (Theatrical Widescreen Edition) | The Chronicles of Riddick - Unrated Director's Cut | — | — | R-WEAK | uncertain |
| MV-069 | Adventures of Ozzie and Harriet. Vol 9 | The Adventures of Ozzie and Harriet, Volume 1 | Harriet | — | R-RUNTIME | uncertain |
| MV-070 | Dragon Ball Z Kai: Season 1 | Dragon Ball Z Kai: Season 1 | Christopher R. Sabat、Colleen Clinkenbeard | Christopher R. Sabat、Colleen Clinkenbeard | R-DIRECTOR | uncertain |
| MV-077 | Three Men And A Little Lady | Three Men & A Little Lady | Adam Greenberg、Emile Ardolino | Emile Ardolino | M-CLUSTER-CONFLICT | uncertain |

## 二、电影：判为不同（different）

| # | 标题 A | 标题 B | 导演 A | 导演 B | 规则 | 当前 |
|---|---|---|---|---|---|---|
| MV-037 | Woo [VHS] | Woo (DVD) | Daisy von Scherler Mayer | Daisy V.S. Mayer | R-DIRECTOR | different |
| MV-039 | Psycho (1960)（1960） | Psycho (1960)（1960） | — | — | R-YEAR-CONFLICT | different |
| MV-056 | Murder In The Clouds | Murder In The Museum | Arthur Pierson、D. Ross Lederman | Sinister Cinema | R-DIRECTOR | different |
| MV-068 | Abilene Town | Abilene Town | Edward L. Marin | Edwin L. Marin | R-DIRECTOR | different |
| MV-073 | The Mask of Zorro | The Mark of Zorro [VHS] | Antonio Banderas、Martin Campbell | Fred Niblo | M-CLUSTER-CONFLICT | different |
| MV-084 | Cyrano De Bergerac [VHS] | Cyrano de Bergerac (Broadway Theatre Archive) | Michael Gordon | Bruce Franchini、William Ball | M-CLUSTER-CONFLICT | different |
| MV-086 | Earn An Income By Publishing Your Own Printed And Mailed Newsletter... Even If You Live On A Remote Island With Only Internet Access To The Outside World! | Earn An Income By Publishing Your Own Printed And Mailed Newsletter... Even If You Live On A Remote Island With Only Internet Access To The Outside World! | — | — | same_title_different_movie | different |
| MV-087 | Antz | Antz | — | — | same_title_different_movie | different |
| MV-088 | Moses | Moses [VHS] | — | — | same_title_different_movie | different |
| MV-089 | The American Civil War | The American Civil War | — | — | same_title_different_movie | different |
| MV-090 | Cyrano de Bergerac (Broadway Theatre Archive) | Cyrano De Bergerac [VHS] | — | — | same_title_different_movie | different |
| MV-091 | Chino [VHS] | Chino [VHS] | — | — | same_title_different_movie | different |
| MV-092 | Das Boot | Das Boot (Director's Cut) | — | — | same_title_different_movie | different |
| MV-093 | Kingdom of Heaven (2-Disc Full-Screen Edition) | Kingdom of Heaven: Director's Cut (Four-Disc Special Edition) | — | — | same_title_different_movie | different |
| MV-094 | .hack//SIGN - Uncovered (Vol. 5) [DVD] | .hack//SIGN - Uncovered (Vol. 5) [DVD] | — | — | same_title_different_movie | different |
| MV-095 | I.Q. [VHS] | I.Q. [VHS] | — | — | same_title_different_movie | different |
| MV-096 | Elektra [VHS] | Elektra | — | — | same_title_different_movie | different |
| MV-097 | Abilene Town | Abilene Town | — | — | same_title_different_movie | different |
| MV-098 | Wag the Dog (New Line Platinum Series) (1997) | Wag the Dog | — | — | same_title_different_movie | different |
| MV-099 | Halloween II (Unrated) | Halloween II (1981) [Blu-ray] | — | — | same_title_different_movie | different |
| MV-100 | Black Narcissus [VHS] | Black Narcissus (The Criterion Collection) [Blu-ray] | — | — | same_title_different_movie | different |

## 三、电影：判为相同（same）抽查 10 条

| MV-022 | Contact (Widescreen Edition) [VHS] | Contact (Widescreen Edition) [VHS] | — | Robert Zemeckis | H-REVIEW-ACCEPT | same |
| MV-030 | Sugar Valentine: Pimp's Tale [VHS] | Sugar Valentine: Pimp's Tale [VHS] | Jean-Claude La Marre | Jean-Claude La Marre | A-TITLE-RUNTIME-FUZZY | same |
| MV-016 | Vengeance Valley [VHS] | Vengeance Valley [VHS] | Richard Thorpe | Richard Thorpe | A-MULTI-FEATURE | same |
| MV-021 | Gossip [VHS] | Gossip [VHS] | Davis Guggenheim | Davis Guggenheim | A-MULTI-FEATURE | same |
| MV-026 | Cobra | Cobra | George P. Cosmatos | George P. Cosmatos | A-MULTI-FEATURE | same |
| MV-041 | Star Trek - The Original Series, Episode 11: Dagger of the Mind VHS | Star Trek - The Original Series, Episode 11: Dagger of the Mind VHS | Gabrielle、Kenneth | Gabrielle、Kenneth | R-WEAK | same |
| MV-001 | And the Band Played On [VHS] | And the Band Played On [VHS] | Roger Spottiswoode | Roger Spottiswoode | H-REVIEW-ACCEPT | same |
| MV-079 | Das Boot | Das Boot (Director's Cut) | — | Wolfgang Petersen | M-PARTIAL | same |
| MV-072 | Moses | Moses [VHS] | — | — | M-PARTIAL | same |
| MV-029 | The Mark of Zorro [VHS] | The Mark of Zorro [VHS] | Fred Niblo | Fred Niblo | H-REVIEW-ACCEPT | same |

## 四、人物：全部 100 对

| # | 姓名 A | 姓名 B | 原始署名 | 共同作品 | 当前 |
|---|---|---|---|---:|---|
| PS-001 | scott | t j scott | Scott / T.J. Scott | 0 | uncertain |
| PS-002 | robert m young | robert young | Robert M. Young / Robert Young | 0 | uncertain |
| PS-003 | bruce humberstone | h bruce humberstone | Bruce Humberstone / H. Bruce Humberstone | 0 | uncertain |
| PS-004 | robert | robert n | Robert / Robert N. | 0 | uncertain |
| PS-005 | b t | e | B t / E-40 | 0 | different |
| PS-006 | b t | m s | B t / M.S. | 0 | different |
| PS-007 | b t | n a | B t / n/a | 0 | different |
| PS-008 | b t | o b | B t / O.B. | 0 | different |
| PS-009 | b t | r | B t / R. | 0 | different |
| PS-010 | b t | v k | B t / V.K. | 0 | different |
| PS-011 | b t | y | B t / Y. | 0 | different |
| PS-012 | e | m s | E-40 / M.S. | 0 | different |
| PS-013 | e | n a | E-40 / n/a | 0 | different |
| PS-014 | e | o b | E-40 / O.B. | 0 | different |
| PS-015 | e | r | E-40 / R. | 0 | different |
| PS-016 | e | v k | E-40 / V.K. | 0 | different |
| PS-017 | e | y | E-40 / Y. | 0 | different |
| PS-018 | m s | n a | M.S. / n/a | 0 | different |
| PS-019 | m s | o b | M.S. / O.B. | 0 | different |
| PS-020 | m s | r | M.S. / R. | 0 | different |
| PS-021 | m s | v k | M.S. / V.K. | 0 | different |
| PS-022 | m s | y | M.S. / Y. | 0 | different |
| PS-023 | n a | o b | n/a / O.B. | 0 | different |
| PS-024 | n a | r | n/a / R. | 0 | different |
| PS-025 | n a | v k | n/a / V.K. | 0 | different |
| PS-026 | n a | y | n/a / Y. | 0 | different |
| PS-027 | o b | r | O.B. / R. | 0 | different |
| PS-028 | o b | v k | O.B. / V.K. | 0 | different |
| PS-029 | o b | y | O.B. / Y. | 0 | different |
| PS-030 | r | v k | R. / V.K. | 0 | different |
| PS-031 | r | y | R. / Y. | 0 | different |
| PS-032 | v k | y | V.K. / Y. | 0 | different |
| PS-033 | mark l lester | mark lester | Mark L. Lester / Mark Lester | 0 | uncertain |
| PS-034 | mark | mark s | Mark / Mark S. | 0 | uncertain |
| PS-035 | debi a monahan | debi monahan | Debi A. Monahan / Debi Monahan | 1 | same |
| PS-036 | eugene | eugene h | Eugene / Eugene H. | 0 | uncertain |
| PS-037 | andrew mclaglen | andrew v mclaglen | Andrew McLaglen / Andrew V. McLaglen | 0 | uncertain |
| PS-038 | eric p sherman | eric sherman | Eric P Sherman / Eric Sherman | 0 | uncertain |
| PS-039 | dwight h little | dwight little | Dwight H. Little / Dwight Little | 0 | uncertain |
| PS-040 | john avildsen | john g avildsen | John Avildsen / John G. Avildsen | 0 | uncertain |
| PS-041 | brendon carter | brendon j carter | Brendon Carter / Brendon J. Carter | 0 | uncertain |
| PS-042 | michael | michael c | Michael / Michael C. | 0 | uncertain |
| PS-043 | chris | chris d | Chris / Chris D. | 0 | uncertain |
| PS-044 | johnny | johnny a | Johnny / Johnny A | 0 | uncertain |
| PS-045 | william a wellman | william wellman | William A. Wellman / William Wellman | 0 | uncertain |
| PS-046 | a edward sutherland | edward sutherland | A. Edward Sutherland / Edward Sutherland | 0 | uncertain |
| PS-047 | maggie | maggie q | Maggie / Maggie Q | 0 | uncertain |
| PS-048 | leslie sansone | leslie sansone d t | Leslie Sansone / Leslie Sansone D T | 1 | same |
| PS-049 | christopher r sabat | christopher sabat | Christopher R. Sabat / Christopher Sabat | 1 | same |
| PS-050 | Kiefer Sutherland | Natalie Sutherland | Kiefer Sutherland / Natalie Sutherland | 0 | different |
| PS-051 | Aubrey O'Day | Nell O'Day | Aubrey O'Day / Nell O'Day | 0 | different |
| PS-052 | Christine Parker | Eleanor Parker | Christine Parker / Eleanor Parker | 0 | different |
| PS-053 | David Ray Griffin | Katie Griffin | David Ray Griffin / Katie Griffin | 0 | different |
| PS-054 | Amber Marshall | George Marshall | Amber Marshall / George Marshall | 0 | different |
| PS-055 | Robert F. Hughes | Wendy Hughes | Robert F. Hughes / Wendy Hughes | 0 | different |
| PS-056 | Adam Cheng | Pei-pei Cheng | Adam Cheng / Pei-pei Cheng | 0 | different |
| PS-057 | Diana Krall | L. Brandon Krall | Diana Krall / L. Brandon Krall | 0 | different |
| PS-058 | Marcelo Alvarez | Miguel A. Alvarez | Marcelo Alvarez / Miguel A. Alvarez | 0 | different |
| PS-059 | Liam Gallagher | Noel Gallagher | Liam Gallagher / Noel Gallagher | 0 | different |
| PS-060 | John Carson | Johnny Carson | John Carson / Johnny Carson | 0 | different |
| PS-061 | Chris Klein | Spencer Klein | Chris Klein / Spencer Klein | 0 | different |
| PS-062 | Paul Jones | Peter Jones | Paul Jones / Peter Jones | 0 | different |
| PS-063 | Alexis Miller | G. Wayne Miller | Alexis Miller / G. Wayne Miller | 0 | different |
| PS-064 | Paul Douglas | Tim Douglas | Paul Douglas / Tim Douglas | 0 | different |
| PS-065 | Dan and Dave Garcia | Dan Garcia | Dan and Dave Garcia / Dan Garcia | 0 | uncertain |
| PS-066 | Antonio Aguilar | Luis Aguilar | Antonio Aguilar / Luis Aguilar | 0 | different |
| PS-067 | Douglas Stanley | Lee Stanley | Douglas Stanley / Lee Stanley | 0 | different |
| PS-068 | Sin Silva | Tom Silva | Sin Silva / Tom Silva | 0 | different |
| PS-069 | B�rbara Mori | Barbara Mori | B�rbara Mori / Barbara Mori | 0 | different |
| PS-070 | John Hays | Robert Hays | John Hays / Robert Hays | 0 | different |
| PS-071 | Dave Chappelle | Joe Chappelle | Dave Chappelle / Joe Chappelle | 0 | different |
| PS-072 | Reality Films | Sender Films | Reality Films / Sender Films | 0 | different |
| PS-073 | Patricia Heaton | Tom Heaton | Patricia Heaton / Tom Heaton | 0 | different |
| PS-074 | Martin Dennis | Oliver Dennis | Martin Dennis / Oliver Dennis | 0 | different |
| PS-075 | Brandt Curtis | by Jamie Lee Curtis | Brandt Curtis / by Jamie Lee Curtis | 0 | different |
| PS-076 | Joel Hodgson | Katrina Hodgson | Joel Hodgson / Katrina Hodgson | 0 | different |
| PS-077 | Tom Kenny | Yvonne Kenny | Tom Kenny / Yvonne Kenny | 0 | different |
| PS-078 | Elizabeth Taylor | Jack Taylor | Elizabeth Taylor / Jack Taylor | 0 | different |
| PS-079 | Joe Wright | Mack Wright | Joe Wright / Mack Wright | 0 | different |
| PS-080 | Fardeen Khan | Irrfan Khan | Fardeen Khan / Irrfan Khan | 0 | different |
| PS-081 | Oliver Stone | Ron Stone | Oliver Stone / Ron Stone | 0 | different |
| PS-082 | Brian Boyer | Charles Boyer | Brian Boyer / Charles Boyer | 0 | different |
| PS-083 | Jake T. Austin | Steve Austin | Jake T. Austin / Steve Austin | 0 | different |
| PS-084 | John McCarthy | Justin McCarthy | John McCarthy / Justin McCarthy | 0 | different |
| PS-085 | Candi Carter | Jim Carter | Candi Carter / Jim Carter | 0 | different |
| PS-086 | Kenneth O. Johnson | Neil Johnson | Kenneth O. Johnson / Neil Johnson | 0 | different |
| PS-087 | Professor David Lee | Robbie Lee | Professor David Lee / Robbie Lee | 0 | different |
| PS-088 | Rob Wallis | Robert Wallis | Rob Wallis / Robert Wallis | 0 | different |
| PS-089 | Jill Baker | Joe Don Baker | Jill Baker / Joe Don Baker | 0 | different |
| PS-090 | by Brad Wright | Chely Wright | by Brad Wright / Chely Wright | 0 | different |
| PS-091 | Charles Boyer | John Boyer | Charles Boyer / John Boyer | 0 | different |
| PS-092 | Mod Squad | Samba Squad | Mod Squad / Samba Squad | 0 | different |
| PS-093 | Harry Connick Jr. | Joy N. Houck Jr. | Harry Connick Jr. / Joy N. Houck Jr. | 0 | different |
| PS-094 | Maximilian Schell | Maximillian Schell | Maximilian Schell / Maximillian Schell | 0 | different |
| PS-095 | Audra McDonald | Christopher McDonald | Audra McDonald / Christopher McDonald | 0 | different |
| PS-096 | Debbie Reynolds | Mike Reynolds | Debbie Reynolds / Mike Reynolds | 0 | different |
| PS-097 | Dale Robertson | Steven Robertson | Dale Robertson / Steven Robertson | 0 | different |
| PS-098 | Bill Murray | Chad Michael Murray | Bill Murray / Chad Michael Murray | 0 | different |
| PS-099 | Rothaford Gray | Sally Gray | Rothaford Gray / Sally Gray | 0 | different |
| PS-100 | Lewis D. Collins | Melissa Collins | Lewis D. Collins / Melissa Collins | 0 | different |

## 五、确认后

```
.venv\Scripts\python.exe crawler\check_eval_labels.py
.venv\Scripts\python.exe crawler\evaluate_entity_matching.py
```
