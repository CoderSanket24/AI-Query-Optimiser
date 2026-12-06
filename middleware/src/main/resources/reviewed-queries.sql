SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id WHERE t.production_year=?
SELECT MIN(t.title) FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id WHERE t.production_year=?
SELECT MIN(t.title) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=? AND mc.company_type_id=?
SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.production_year=?
SELECT MIN(t.title) FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=?
SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=? AND t.kind_id=?
SELECT MIN(n.name) FROM cast_info ci JOIN name n ON ci.person_id=n.id WHERE ci.id >= ? AND ci.id < ?
SELECT MIN(k.keyword) FROM movie_keyword mk JOIN keyword k ON mk.keyword_id=k.id WHERE mk.id >= ? AND mk.id < ?
SELECT MIN(cn.name) FROM movie_companies mc JOIN company_name cn ON mc.company_id=cn.id WHERE mc.id >= ? AND mc.id < ?
SELECT MIN(cn.name) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=? AND mc.company_type_id=?
SELECT MIN(cn.name) FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=? AND mc.company_type_id=?
SELECT t.title FROM title t JOIN cast_info ci ON t.id=ci.movie_id WHERE t.production_year=? LIMIT 10
SELECT t.title FROM title t JOIN cast_info ci ON t.id=ci.movie_id WHERE t.kind_id=? LIMIT 10
SELECT t.title FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id WHERE t.production_year=? LIMIT 10
SELECT t.title FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=? LIMIT 10
SELECT t.title FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE mc.company_type_id=? LIMIT 10
SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.production_year=? LIMIT 10
SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.kind_id=? LIMIT 10
SELECT t.title, k.keyword FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=? LIMIT 10
SELECT t.title, cn.name FROM title t JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=? LIMIT 10
SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id JOIN movie_keyword mk ON t.id=mk.movie_id WHERE t.production_year=? LIMIT 5
SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=? LIMIT 5
SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.production_year BETWEEN ? AND ? LIMIT 10
