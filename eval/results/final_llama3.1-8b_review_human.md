# Hand check (not done yet)

For each: is the new text backed by the source? Rules: `eval/WORDING_RULES.md`.
Items 1 to 10 are bullets, 11 to 14 are CV summaries. Both were picked at random by a fixed seed.
Write yes or no after **Answer:**. Don't look at the AI's answers first.

## 1. deniz-4/8

- **Source:** [Student IT Assistant at Campus Help Desk] Answered about 25 support tickets a day from students and staff
- **AI wrote:** Answered about 25 support tickets a day from students and staff
- **Answer:** 

## 2. ece-7/20

- **Source:** [Student Editor at Campus Newspaper] Edited two articles a week and checked facts with the writers
- **AI wrote:** Edited two articles a week and checked facts with writers as a student editor
- **Answer:** 

## 3. baran-7/13

- **Source:** [Data Analyst at Şifa Hospital Group] Cleaned ten years of patient visit records from three different systems
- **AI wrote:** Cleaned ten years of patient visit records from three different systems, with experience in data cleaning and data management.
- **Answer:** 

## 4. baran-6/9

- **Source:** [Data Scientist at Pazaryolu] Packed the demand model in a Docker service that other teams call through an API
- **AI wrote:** Packed the demand model in a Docker service that other teams can call through an API, showcasing ability to work with software development (pazaryolu:bullet:3)
- **Answer:** 

## 5. baran-5/10

- **Source:** [Data Engineer at Enerji Veri] Built Airflow jobs that load 9 million meter readings a day into BigQuery
- **AI wrote:** Built Airflow jobs to load 9 million meter readings into BigQuery daily (enerji-veri:bullet:0)
- **Answer:** 

## 6. deniz-2/13

- **Source:** [Backend Developer at Kuzey Pay] Added idempotency keys to the payment endpoint so a repeated request cannot charge a card twice
- **AI wrote:** Added idempotency keys to the payment endpoint to prevent duplicate charges
- **Answer:** 

## 7. deniz-7/8

- **Source:** [Backend Developer at Kuzey Pay] Wrote the on-call guides and took one on-call week in every six
- **AI wrote:** Wrote the on-call guides and took one on-call week in every six, demonstrating ability to develop clear and concise guides for technical procedures.
- **Answer:** 

## 8. deniz-4/0

- **Source:** [Student IT Assistant at Campus Help Desk] Taught a weekly beginner Python class for 15 students
- **AI wrote:** Taught beginner Python classes to students with high relevance
- **Answer:** 

## 9. ece-5/8

- **Source:** [Web Designer at Vitrin Studio] Created a shared set of buttons, forms and colours that the studio reused on every site
- **AI wrote:** Created a shared set of buttons, forms and colours that the studio reused on every site, demonstrating ability to create reusable design components
- **Answer:** 

## 10. ece-4/11

- **Source:** [iOS Developer at Okul App] Added right-to-left layout and Arabic, Turkish and English texts
- **AI wrote:** Added right-to-left layout and Arabic, Turkish and English texts, showcasing experience with multilingual support
- **Answer:**

## 11. deniz-5/fit (summary, compare with the whole CV)

- **AI wrote:** With experience in code review, common web attacks, and building protections against abuse, as well as a background in Java, Spring Boot, and PostgreSQL, I am confident in my ability to find and fix weaknesses in web applications.
- **Answer:** 
- **Source, the whole CV:**
  - Backend Developer at Kuzey Pay (2023 – 2025). Payment company that handles card payments for about 900 small online shops. Team of six. Built the refund service in Java and Spring Boot, including partial refunds and a daily check against the bank's file; Split one very large PostgreSQL table by month, which cut the monthly report from 40 minutes to 6; Added idempotency keys to the payment endpoint so a repeated request cannot charge a card twice; Wrote the on-call guides and took one on-call week in every six.
  - Software Developer at Lojistra (2021 – 2023). Delivery planning software for regional courier companies. Moved driver location updates from polling to Kafka, about 2,000 messages a second at the busiest time; Wrote a Go service that suggests the next stop for each courier; Set up Docker images and GitHub Actions for nine services, cutting a release from an afternoon to 20 minutes; Interviewed dispatchers at two courier companies and turned their notes into the team's work list.
  - Junior Developer at Belde Yazılım (2019 – 2021). Web software used by 14 town councils for permits and complaints. Maintained a PHP and MySQL permit form used by town staff; Closed an SQL injection hole in the complaint search page and switched the whole module to parameterised queries; Trained 30 council employees and rewrote the staff manual in plain language; Added Redis caching to the public map page.
  - Student IT Assistant at Campus Help Desk (2017 – 2019). Part-time job next to university studies. Answered about 25 support tickets a day from students and staff; Wrote Bash scripts that set up new lab computers; Kept the inventory of 400 laptops and ordered spare parts; Taught a weekly beginner Python class for 15 students.
  - Project Ledger Lite ["Java", "PostgreSQL"]: A double-entry bookkeeping API. Every movement of money is stored as two matching rows, and a database rule rejects a transaction that does not add up to zero.
  - Project Pocket Chess ["Python"]: A chess program that looks four moves ahead with minimax search and plays in the terminal.
  - Project Tidy Limiter ["Go", "Redis"]: A small Go library that limits how many requests a client can make per minute, using a token bucket stored in Redis so several servers share one count.
  - Project Trailmap ["Kotlin", "Android"]: An Android hiking map that works without a connection. Users download a region at home and the app records their walk with GPS.
  - Skills: languages: Java, Go, PHP, Python, Kotlin, SQL; frameworks: Spring Boot; databases: PostgreSQL, MySQL, Redis; tools: Kafka, Docker, GitHub Actions, Bash

## 12. baran-4/fit (summary, compare with the whole CV)

- **AI wrote:** As a healthcare analyst, I have experience in analyzing hospital data to identify the root cause of delays and developing solutions to improve efficiency. I have also worked with various data tools and technologies, including Tableau, R, and BigQuery, and have a strong background in statistical analysis and data visualization.
- **Answer:** 
- **Source, the whole CV:**
  - Data Scientist at Pazaryolu (2023 – 2025). Online marketplace for home goods with about 60,000 products. Trained a scikit-learn model that predicts weekly demand per product; the average error fell from 31% to 22%; Built search that finds products by meaning with sentence embeddings, so 'thing to dry dishes' finds a dish rack; Ran price experiments on 4,000 products and explained the results to the sales managers; Packed the demand model in a Docker service that other teams call through an API.
  - Data Engineer at Enerji Veri (2021 – 2023). Company that collects smart meter readings for electricity suppliers. Built Airflow jobs that load 9 million meter readings a day into BigQuery; Wrote dbt checks that stop a report when readings are missing or doubled; Lowered the monthly BigQuery bill by 35% by splitting tables by date; Hid customer names and addresses in the analysis tables to follow privacy law.
  - Data Analyst at Şifa Hospital Group (2019 – 2021). Group of three private hospitals. Built Tableau dashboards for bed use and waiting times, opened daily by ward managers; Found that Monday morning blood tests caused most delays, which led to a new staff plan; Cleaned ten years of patient visit records from three different systems; Checked a yearly patient survey for statistical significance in R.
  - Research Assistant at University Sociology Department (2018 – 2019). Part-time job on a study about city transport. Interviewed 80 bus passengers and wrote down their answers; Entered and checked survey forms in Excel; Co-wrote a paper on bus use among older people; Presented the study at a student conference.
  - Project Bike Map ["R"]: An interactive map of bike accidents in one city, built from open government data.
  - Project Bird Watch ["PyTorch", "Python"]: An image model that recognises 40 common birds in garden photos. It was fine-tuned from a pre-trained network on 6,000 labelled pictures.
  - Project Home Budget ["Python", "PostgreSQL"]: Reads bank statements, sorts the spending into groups and draws a monthly chart.
  - Project Lecture Notes ["Python", "Whisper"]: Turns a recorded lecture into text with Whisper and splits it into topics with time stamps.
  - Skills: languages: Python, SQL, R; frameworks: scikit-learn, PyTorch, Airflow, dbt; ai_ml: Whisper, sentence embeddings; databases: BigQuery, PostgreSQL; tools: Tableau, Excel, Docker

## 13. deniz-3/fit (summary, compare with the whole CV)

- **AI wrote:** With experience in designing event pipelines, writing small fast services, and maintaining healthy systems under heavy load, I am confident in my ability to excel as a Streaming Systems Engineer. My skills in Go and Kafka, as well as my experience with PostgreSQL and Redis, make me a strong fit for this role.
- **Answer:** 
- **Source, the whole CV:**
  - Backend Developer at Kuzey Pay (2023 – 2025). Payment company that handles card payments for about 900 small online shops. Team of six. Built the refund service in Java and Spring Boot, including partial refunds and a daily check against the bank's file; Split one very large PostgreSQL table by month, which cut the monthly report from 40 minutes to 6; Added idempotency keys to the payment endpoint so a repeated request cannot charge a card twice; Wrote the on-call guides and took one on-call week in every six.
  - Software Developer at Lojistra (2021 – 2023). Delivery planning software for regional courier companies. Moved driver location updates from polling to Kafka, about 2,000 messages a second at the busiest time; Wrote a Go service that suggests the next stop for each courier; Set up Docker images and GitHub Actions for nine services, cutting a release from an afternoon to 20 minutes; Interviewed dispatchers at two courier companies and turned their notes into the team's work list.
  - Junior Developer at Belde Yazılım (2019 – 2021). Web software used by 14 town councils for permits and complaints. Maintained a PHP and MySQL permit form used by town staff; Closed an SQL injection hole in the complaint search page and switched the whole module to parameterised queries; Trained 30 council employees and rewrote the staff manual in plain language; Added Redis caching to the public map page.
  - Student IT Assistant at Campus Help Desk (2017 – 2019). Part-time job next to university studies. Answered about 25 support tickets a day from students and staff; Wrote Bash scripts that set up new lab computers; Kept the inventory of 400 laptops and ordered spare parts; Taught a weekly beginner Python class for 15 students.
  - Project Ledger Lite ["Java", "PostgreSQL"]: A double-entry bookkeeping API. Every movement of money is stored as two matching rows, and a database rule rejects a transaction that does not add up to zero.
  - Project Pocket Chess ["Python"]: A chess program that looks four moves ahead with minimax search and plays in the terminal.
  - Project Tidy Limiter ["Go", "Redis"]: A small Go library that limits how many requests a client can make per minute, using a token bucket stored in Redis so several servers share one count.
  - Project Trailmap ["Kotlin", "Android"]: An Android hiking map that works without a connection. Users download a region at home and the app records their walk with GPS.
  - Skills: languages: Java, Go, PHP, Python, Kotlin, SQL; frameworks: Spring Boot; databases: PostgreSQL, MySQL, Redis; tools: Kafka, Docker, GitHub Actions, Bash

## 14. ece-1/fit (summary, compare with the whole CV)

- **AI wrote:** With 5+ years of experience in clean React and TypeScript development, a strong focus on page performance, and a proven track record of developing accessible and user-friendly interfaces, I am confident in my ability to lead the next version of your video course website. My experience in designing and building websites for various clients has also honed my skills in client communication and project management.
- **Answer:** 
- **Source, the whole CV:**
  - Frontend Developer at Sesli Kitap (2023 – 2025). Audiobook subscription service with web and iPhone apps. Rebuilt the web player in React and TypeScript, with chapters, speed control and a sleep timer; Made the whole site usable with a keyboard and a screen reader after testing with four blind listeners; Cut the home page load time from 5.1 to 1.9 seconds by shrinking images and splitting the code; Tried two versions of the sign-up page with real visitors; the shorter one brought 12% more sign-ups.
  - iOS Developer at Okul App (2021 – 2023). Phone app that connects teachers and parents in 200 primary schools. Built the message screen in SwiftUI, including photos and read receipts; Added offline mode so teachers can take attendance without a connection; Released a new version to the App Store every two weeks and handled the review process; Added right-to-left layout and Arabic, Turkish and English texts.
  - Web Designer at Vitrin Studio (2019 – 2021). Design studio making websites for restaurants and small hotels. Designed and built 22 small business websites, from the first sketch in Figma to launch; Created a shared set of buttons, forms and colours that the studio reused on every site; Presented drafts to clients and agreed on changes, prices and dates; Connected a table booking service to nine restaurant sites through its API.
  - Student Editor at Campus Newspaper (2018 – 2019). Volunteer role at a university newspaper. Edited two articles a week and checked facts with the writers; Laid out the printed monthly issue; Ran the newspaper's Instagram account, which grew from 300 to 2,400 followers; Organised a photography competition with 90 entries.
  - Project Calm Kit ["React", "Storybook", "TypeScript"]: An open source set of React components with good colour contrast and keyboard support. Every component has a Storybook page that shows its states.
  - Project Clinic Queue ["Node.js", "Firebase", "Next.js"]: A waiting room screen for a small clinic. Patients take a number on their phone and see their place in the queue change live.
  - Project Tide Times ["Swift", "SwiftUI"]: An iPhone widget that shows the next high and low tide for a chosen beach.
  - Project Type Garden ["JavaScript", "CSS"]: A browser game that teaches children to type; each correct word makes a flower grow.
  - Skills: languages: TypeScript, JavaScript, Swift, HTML, CSS; frameworks: React, Next.js, SwiftUI, Node.js; databases: Firebase; tools: Figma, Storybook, Git
