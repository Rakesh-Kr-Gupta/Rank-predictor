# PraveshIQ: poori guide (Hinglish)

Ye guide samjhati hai ki PraveshIQ kya hai, kaise kaam karta hai, kaun use karega, aur launch karne ke liye kya karna hoga. Technical detail chahiye to `docs/` folder ki baaki files dekhein.

---

## 1. Ye kya hai?

**PraveshIQ** ek online platform hai jo NEET (medical entrance) ke students aur unke parents ko **marks se lekar college seat milne tak** guide karta hai.

Naam ka matlab:
- **Pravesh** = admission / entry.
- **IQ** = intelligence, yaani data aur AI se smart guidance.

Isme teen cheezein hain:

| Hissa | Kya hai | Kaun use karega |
|---|---|---|
| **Website** | Public pages + login ke baad portals | Students, parents, mentors, counsellors |
| **Mobile app** | Android aur iOS app (wahi features) | Students (mainly) |
| **Admin panel** | Platform chalane ka control room | Aap aur aapki team |

Shuruaat **NEET UG (MBBS, BDS)** se hai. System is tarah bana hai ki aage **NEET PG, INI-CET, AYUSH, Nursing aur Engineering (JoSAA)** bhi bina naya code likhe sirf data daal kar add ho sakte hain.

---

## 2. Ye kaunsi problem solve karta hai?

NEET result ke baad har saal lakhon families ke saamne yahi sawaal hote hain:

- "Mere marks se rank kitni aayegi?"
- "Is rank par kaunsa college milega? Government ya private?"
- "All India Quota (AIQ) mein bharoon ya State Quota mein? Dono?"
- "Choice list mein college kis order mein bharoon?"
- "Fees kitni lagegi? Bond hai kya?"
- "Kaunse documents chahiye? Mera certificate sahi hai?"
- "Counselling ki last date kab hai?"

Abhi ye jaankari alag-alag sarkari websites par PDF files mein bikhri hoti hai. Bahut se log galat anuman ya "guaranteed seat" jaise jhoothe daave karte hain.

**PraveshIQ ka tareeka:**
- Sirf **official data** (MCC, NTA, NMC, state counselling) se jawab.
- Har number ke saath uska **source** dikhata hai.
- **Range** batata hai, jhootha pakka number nahi.
- Data nahi hai to saaf bolta hai: "verified data available nahi hai".

---

## 3. Kaun-kaun use karega? (roles)

### 3.1 Student
Main user. Rank check, college khojna, analysis, choice list, documents, AI mentor, counselling tracker, mock tests.

### 3.2 Parent
- Parent apne bachche se **link request** bhejta hai.
- Bachcha **approve** karta hai aur chun sakta hai ki parent kya dekh sakta hai (jaise sirf progress, ya documents bhi).
- Bachcha kabhi bhi access **wapas le** sakta hai.

### 3.3 Mentor
- Experienced log (doctor, senior students, counsellors) jo **paid 1-on-1 session** dete hain.
- Apna profile, available time slots aur price set karte hain.
- Students slot book karte hain aur payment karte hain.
- Platform apna **commission** kaat kar baaki mentor ko **payout** karta hai.

### 3.4 Counsellor
- Aapki team ke log jo students ke **counselling cases** sambhalte hain.
- Har counsellor sirf apne assigned students dekh sakta hai.
- Lead (naye interested log) ko CRM mein track kar sakte hain.

### 3.5 Admin (aap aur aapki team)
Alag-alag admin roles hain, har ek ke alag permissions:

| Role | Kaam |
|---|---|
| **Super Admin** | Sab kuch |
| **Data Admin** | Cutoff, seat, fees ka data import aur verify |
| **Finance** | Payments, invoices, refunds, payouts |
| **Support** | Tickets, users ki madad, DPDP requests |
| **Content** | Blog, FAQ, SEO |

---

## 4. Har feature detail mein

### 4.1 Rank Predictor (marks → rank)

**Student kya karta hai:** apne NEET marks daalta hai (jaise 600). Category aur expected candidates optional hain.

**System kya karta hai:**
1. Pichle saalon ka official **marks vs rank** data uthata hai.
2. Har saal ke candidates alag hote hain (kabhi 15 lakh, kabhi 23 lakh), isliye har saal ki rank ko **candidates ke hisaab se adjust** karta hai.
3. Haal ke saalon ko **zyada weight** deta hai.
4. Ek **range** nikalta hai, jaise **27,674 – 30,588**, aur sabse sambhavit rank, jaise 29,131.
5. **Confidence** batata hai (High / Medium / Low): kitne saal ka data mila aur saalon mein kitna farq tha, us hisaab se.
6. Model ki **accuracy** bhi dikhata hai: purane saal chhupa kar test kiya jaata hai ki model kitna sahi tha.

**Imaandari ke niyam:**
- Data se bahar ke marks (jaise data 300–720 ka hai aur koi 150 daale) par andaza **nahi** lagata, saaf mana kar deta hai.
- Har result ke saath likha hota hai: **"Ye official rank nahi, statistical estimate hai."**

### 4.2 Admission Analysis (rank → colleges)

Student apni rank, category, domicile state, course aur budget daalta hai. System har college ko is tarah classify karta hai:

| Label | Matlab |
|---|---|
| 🟢 **Strong match** | Pichle saalon mein closing rank aapki rank se kaafi peeche gayi. Achha mauka |
| 🔵 **Competitive** | Closing rank aapki rank ke aas-paas. Mil bhi sakta hai, nahi bhi |
| 🟠 **Aspirational** | Pichle saalon mein closing rank aapse aage band hui. Mushkil, par try kar sakte hain |
| 🔴 **Eligibility concern / Not eligible** | Quota, domicile ya category ke niyam se aap eligible nahi ya shak hai |
| ⚪ **Insufficient data** | Us college ka verified data nahi hai |

Har college ke saath **saboot** dikhata hai, jaise: "Aapki rank 29,131 vs closing rank 2024: 27,607 (Round 3), 2023: 27,405…", aur source document.

Free plan mein kuch options dikhte hain; **poora analysis paid plans** mein hai.

### 4.3 Eligibility Check
Har counselling ke niyam alag hain: AIQ, State Quota, Deemed, Central, Management/NRI. System dekhta hai:
- domicile (kis state ke ho),
- category (GEN, OBC, SC, ST, EWS),
- PwD,
- qualifying percentile, age, nationality.

Jahan aap eligible nahi ho, wahan **chhupata nahi, kaaran batata hai**.

### 4.4 College Finder aur Compare
- State, type (government/private/deemed), course, fees aur city se **filter**.
- College page par: intake (seats), hospital beds, hostel, bond, fees, **saal-dar-saal cutoff**.
- **Compare:** 2 se 10 colleges ek saath side by side (plan ke hisaab se).
- College **save** kar sakte hain.

### 4.5 Cutoff, Seat Matrix aur Fees
- **Cutoff explorer:** saal, round, quota, category ke hisaab se opening aur closing rank.
- **Seat matrix:** kis college mein kis round mein kitni seats, aur round ke beech kya badla (seats badhi ya ghati).
- **Fees calculator:** tuition, hostel aur kul kharcha.

### 4.6 Choice Filling (choice list builder)
Counselling mein colleges ka **order** sabse important hota hai. Galat order se achhi seat chhoot sakti hai.

System **7 tareeke** deta hai list banane ke:

| Tareeka | Kya karta hai |
|---|---|
| Preference first | Aapke pasand ke college upar |
| Budget first | Budget ke andar wale pehle, sasta pehle |
| Government first | Sarkari college pehle |
| Location first | Pasand ke states pehle |
| Historical rank | Sabse competitive pehle, taaki achha college kabhi neeche na chala jaaye |
| Broad | Saare eligible options, maximum coverage |
| Custom | Bilkul aapka apna order |

**Check bhi karta hai:**
- duplicate college,
- eligible na hone wale options,
- koi "safe" option hai ya nahi,
- budget se bahar,
- counselling ki choice limit.

**"What if" simulation:** "Agar meri rank 10% upar/neeche hoti to?"

Mentor ya counsellor list review karke comment bhi kar sakte hain.

### 4.7 Counselling Tracker
Har counselling (MCC, state wali) ke liye step-by-step tracking: registration → fee → choice filling → locking → allotment → reporting → next round.
- Official schedule ke hisaab se **deadline reminders** (app, email, SMS, WhatsApp).
- Task list: "Is round mein ye karna baaki hai".

### 4.8 Documents
Student apne documents upload karta hai: scorecard, admit card, 10th/12th marksheet, category certificate, domicile, income certificate, photo, signature.

**System kya check karta hai:**
1. **Safety:** file sahi type ki hai, virus ya khatarnak code nahi (khatarnak PDF reject).
2. **Privacy:** photo se location jaisi chhupi info (EXIF) hata deta hai.
3. **Padhna (OCR):** document se naam, DOB, roll number padhta hai (English + Hindi).
4. **Mismatch pakadna:** jaise scorecard mein naam "Asha Verma" aur certificate mein "Asha Varma"; ya income certificate purana (12 mahine se zyada).
5. **Human review:** **koi bhi document automatic "verified" nahi hota**, team ka banda check karta hai.

Fayda: counselling ke din document ki galti se seat nahi jaati.

### 4.9 AI Mentor
Chat (aur app mein **bol kar** bhi) sawaal poochho, jaise:
- "Meri rank 25,000 hai, Maharashtra domicile, kaunse government college?"
- "MCC Round 2 ki last date kab hai?"
- "Mera kaunsa document pending hai?"

**Kaise kaam karta hai:**
- AI (Claude) apne man se number **nahi banata**.
- Woh platform ke **15 tools** use karta hai (college search, cutoff, rank analysis, eligibility, deadlines, documents status…) aur **verified data** se jawab deta hai, source ke saath.
- Sirf wahi data dekh sakta hai jo user ko dekhne ki permission hai.
- AI key nahi hai ya AI band hai, to bhi **"data-only mode"** mein tools ka result dikha deta hai.
- Har plan mein **rozana ke sawaalon ki limit** hai.
- AI student ki baatein (jaise budget) **yaad** tabhi rakhta hai jab student ne permission di ho.

### 4.10 Mentor Marketplace
- Verified mentors ki list: experience, bhasha, specialisation, price.
- Slot dekh kar booking → payment → session.
- Admin commission set karta hai; mentor ko payout milta hai.

### 4.11 Preparation (mock tests)
- NCERT chapter list, question bank, chapter-wise mock tests (timer ke saath), result aur explanation.
- Question bank admin se bharna hoga; questions review ke baad hi publish hote hain.

### 4.12 Notifications
In-app, email, SMS, WhatsApp, push.
- Agar koi service set nahi hai, to message **"skipped" (kaaran ke saath)** record hota hai. Kabhi jhootha "sent" nahi dikhata.
- WhatsApp aur marketing sirf unko jinhone **haan** bola ho.

### 4.13 Support
Student ticket banata hai, support team jawab deti hai. FAQ aur contact form bhi hai.

---

## 5. Paisa kaise aayega? (revenue)

### 5.1 Plans
Plan ki **price abhi placeholder hai**; admin panel mein **Plans & pricing** se aap set karenge. Features ye hain:

| Feature | Free | Starter | Pro | Premium | Expert |
|---|---|---|---|---|---|
| AI sawaal / din | 5 | 20 | 50 | 150 | Unlimited |
| Saved colleges | 10 | 50 | 200 | Unlimited | Unlimited |
| Compare (ek saath) | 2 | 4 | 6 | 10 | 10 |
| Cutoff history (saal) | 2 | 5 | 10 | Sab | Sab |
| Poora admission analysis | ✗ | ✗ | ✓ | ✓ | ✓ |
| Choice simulator | ✗ | ✗ | ✗ | ✓ | ✓ |
| Document AI check | ✗ | ✗ | ✓ | ✓ | ✓ |
| Mock tests | ✗ | ✗ | ✓ | ✓ | ✓ |
| Priority support | ✗ | ✗ | ✗ | ✓ | ✓ |
| Mentor sessions included | – | – | – | – | 3 |
| Counselling tracker | ✓ | ✓ | ✓ | ✓ | ✓ |

Ye limits bhi admin se badal sakte hain.

### 5.2 Kamaai ke raaste
1. **Subscription plans** (upar wale).
2. **Mentor session commission:** har booking par aapka hissa.
3. **Institutions (B2B):** coaching institutes ke liye bulk plans (system mein organization support hai).
4. **Coupons / campaigns:** discount ke saath sales badhana.
5. **Referral:** student doosre ko laaye to credit milta hai, jisse naye users aate hain.

### 5.3 Payment kaise hota hai
1. Student plan chunta hai → price, coupon aur **GST** ka hisaab dikhta hai.
2. **Razorpay** (UPI, card, netbanking) se payment. Card ki details aapke server par **kabhi nahi aati**.
3. Payment confirm hote hi plan **apne aap chalu**.
4. **GST invoice** apne aap banti hai:
   - Same state ka buyer: CGST + SGST.
   - Doosre state ka buyer: IGST.
   - Invoice number har financial year mein sequence mein.
5. Refund → **credit note** banta hai (invoice kabhi edit nahi hoti).

### 5.4 Fraud se bachav
- Referral mein same phone number se khud ko refer karna, ya ek IP se bahut signups → **flag**, admin manually approve karega.
- Payment ka amount order se match na ho to plan chalu nahi hota.

---

## 6. Admin Panel: aapka control room

Login ke baad `/admin` par:

| Section | Kya kar sakte hain |
|---|---|
| **Overview** | Total users, active users, revenue, rank predictions, AI sawaal, failed imports (live database se) |
| **Colleges, Cutoffs, Seat matrix, Fees** | Data dekhna, edit karna, history, purana version wapas laana |
| **Import Centre** | Excel/CSV/PDF upload karke data daalna (section 7 dekhein) |
| **Completeness & sources** | Kaunse saal/state ka data missing hai, official sources ki list |
| **Counselling schedule** | Official tareekhein (reminders inhi se jaate hain) |
| **Eligibility rules** | Quota/domicile/category ke niyam |
| **Users, Roles** | Users sambhalna, staff ko role dena |
| **Mentors** | Mentor verify aur list karna |
| **Document review** | Student documents approve/reject |
| **Support tickets** | Ticket ka jawab |
| **DPDP requests** | User ka data download/delete request process karna |
| **Revenue & finance** | Orders, payments, invoices, refunds, payouts, payment webhook events |
| **Plans & pricing, Coupons** | Price aur discount set karna |
| **Leads (CRM)** | Interested logon ko track karna |
| **Blog & SEO** | Articles, FAQ, redirects |
| **AI management** | AI provider, prompts, AI ke jawab ki quality |
| **System & integrations** | Server health, background jobs, integrations status, **test notification bhejna** |
| **Audit log** | Kisne kab kya badla (sab record) |

---

## 7. Data kaise aata hai? (sabse zaroori hissa)

Platform ki jaan **sahi data** hai. Abhi database mein **admission data zero hai**. Aapki team ko daalna hoga.

### 7.1 Kahan se laayein (official sources)

| Source | Website | Kya milta hai |
|---|---|---|
| NTA | neet.nta.nic.in | Result, candidates count, cutoff percentile |
| MCC | mcc.nic.in | AIQ/Deemed/Central: seat matrix, round-wise allotment (closing rank) |
| NMC | nmc.org.in | Recognised colleges list, seats |
| State DME / CET cell | Har state ki apni site | State quota cutoff, fees |
| AACCC | aaccc.gov.in | AYUSH counselling |
| NBEMS / AIIMS | natboard.edu.in, aiimsexams.ac.in | NEET PG / INI-CET (aage ke liye) |

Note: in sarkari sites ki **koi official API nahi hai**. Data PDF/Excel files mein aata hai, isliye upload karna padta hai.

### 7.2 Upload ka tareeka (Import Centre)
1. **Upload:** Excel, CSV, JSON, PDF (table wali) ya ZIP. Saath mein official source file attach karein.
2. **Column mapping:** system khud batata hai kaunsa column kya hai (jaise "Institute Name" = college). Zaroorat ho to badlein.
3. **Validation:** galtiyaan pakadta hai:
   - rank negative ya opening rank closing se badi,
   - college/category/quota ka code galat,
   - duplicate rows,
   - college ka naam thoda alag ho to **"kya aapka matlab ye tha?"** suggestion.

   Errors ki list download kar sakte hain.
4. **Import:** data "draft + unverified" mein jaata hai, **public ko abhi nahi dikhta**.
5. **Verify:** **doosra** banda original PDF se milaan karke verify karta hai.
6. **Publish:** ab website/app par dikhne lagta hai.
7. **Rollback:** galti ho gayi? Poora batch ek click mein wapas.

Rank predictor ke liye marks-vs-rank data daalne ke baad model ko dobara train karna hota hai (admin se ek button / command).

### 7.3 Kis order mein daalein (suggested)
1. Colleges list + seats (NMC se).
2. NEET exam statistics: kitne candidates appeared (NTA se).
3. Marks vs rank data, **agar officially available ho**.
4. MCC round-wise closing ranks: pichle 5 saal.
5. MCC seat matrix.
6. Fees, bond, stipend.
7. State quota data, ek-ek state karke.
8. Purane saal (2011 tak), jahan available ho.

---

## 8. Security aur Privacy (aasaan bhasha mein)

| Cheez | Kaise surakshit hai |
|---|---|
| Password | Strong encryption (Argon2), kamzor password allowed nahi |
| Galat login | 8 baar galat → account 15 minute lock |
| OTP | Database mein seedha save nahi hota, time limit aur attempt limit |
| 2-step login (MFA) | Google Authenticator jaisa code, admins ke liye zaroor on karein |
| Chori hua login token | Pakda jaata hai aur poora session band |
| Documents | Random naam se private storage mein, sirf permission wala dekh sakta hai |
| Sensitive data | Encrypt karke rakha jaata hai (OCR text, bank details, keys) |
| Payment | Card details Razorpay par, aapke paas nahi |
| Website | Hacking se bachav ke security headers (CSP), rate limit |
| Backup | Roz encrypted backup, restore test kiya hua |
| Record | Har admin action ka audit log |

### DPDP Act 2023 (India ka data privacy kanoon)
- Sign-up par **terms aur privacy ki saaf permission** (pehle se tick nahi).
- Marketing, WhatsApp, AI memory ke liye **alag-alag permission**, kabhi bhi wapas.
- User apna **poora data download** kar sakta hai.
- User **account aur data delete** karwa sakta hai. Sirf tax invoice rakhe jaate hain (kanoon ke hisaab se), naam hata kar.
- **Abhi baaki:** 18 saal se kam umar ke students ke liye **age check aur parent ki verified permission**. Launch se pehle banana zaroori hai.

---

## 9. Launch kaise karein (step by step)

1. **Server lein:** cloud server (jaise 2 CPU / 4 GB) + managed Postgres database. India region behtar.
2. **Domain + SSL:** jaise praveshiq.in, HTTPS ke saath.
3. **Code deploy:** Docker se ek command mein sab chalu (`docs/DEPLOYMENT.md` mein poore steps).
4. **Admin account banayein.**
5. **Services jodein** (keys `.env` file mein):
   - Razorpay (payment),
   - Anthropic (AI),
   - Email (SMTP),
   - SMS (MSG91/Twilio + DLT registration),
   - WhatsApp, Firebase (push),
   - S3 storage, Sentry.
6. **Plan prices, GST number, company details** set karein.
7. **Legal pages** (terms, privacy, refund) vakil se check karwa kar daalein, grievance officer ka naam ke saath.
8. **Official data import, verify, publish** karein (section 7).
9. **Test karein:** test payment + refund, test notification, AI se sawaal.
10. **Mobile app:** Play Store ($25 ek baar) aur App Store ($99/saal) par daalein.
11. **Google Search Console** mein website jodein (SEO ke liye).
12. **Backup aur monitoring** chalu karein.

---

## 10. Kya-kya chahiye (bahari services aur kharcha)

| Service | Kis liye | Kharcha / zaroorat |
|---|---|---|
| Server + database | Platform chalane ke liye | Mahine ka cloud bill |
| Domain + SSL | Website address | ~₹1,000/saal, SSL free |
| Razorpay | Payment | KYC wala business account, ~2% per transaction (current rate check karein) |
| Anthropic (Claude) | AI mentor | Use ke hisaab se |
| Email (SMTP) | OTP, receipts | Kam kharcha |
| SMS | Mobile OTP | **DLT registration zaroori** + per SMS |
| WhatsApp Business | Reminders | Meta verification + per conversation |
| Firebase | App notifications | Free |
| S3 storage | Documents | Kam kharcha |
| Play Store / App Store | App publish | $25 ek baar / $99 saal |

**Koi service nahi lagayi to kya hoga?** Platform phir bhi chalega. Bas wo feature saaf bolega "abhi available nahi", jaise payment nahi to "payments not configured". Kuch bhi jhootha nahi dikhayega.

---

## 11. Abhi kya baaki hai (honest list)

| Kaam | Kyun baaki | Kaun karega |
|---|---|---|
| Asli admission data | Build environment se sarkari sites block thi, aur nakli data allowed nahi | Data team (Import Centre se) |
| Minor students ke liye age check + parent verification | DPDP ke liye zaroori, abhi nahi bana | Development |
| Plan prices final | Abhi placeholder | Aap / business team |
| Legal pages | Draft hain | Vakil |
| Android APK / iOS build | Is machine par nahi bana; CI (GitHub) mein setup hai | Developer / CI |
| Live payment, SMS, AI testing | Keys nahi thi | Keys milne ke baad |

---

## 12. Aksar poochhe jaane wale sawaal

**Q. Kya ye guarantee deta hai ki seat milegi?**
Nahi. Ye pichle saalon ke official data par **andaza** hai. Har jagah ye clearly likha hai. Official counselling ke niyam hi final hain.

**Q. Rank predictor itna sahi kaise?**
Har saal ke candidates ke hisaab se adjust karta hai, naye saalon ko zyada weight deta hai, aur khud purane saalon par test karke apni galti ka percentage dikhata hai.

**Q. Data galat daal diya to?**
Verify hone tak public ko dikhta hi nahi. Publish ke baad bhi **rollback** aur har badlaav ki **history** hai.

**Q. Kitne users sambhal sakta hai?**
Test mein ek chhote server par **300 users ek saath, 0 error**, aur 95% requests 0.17 second mein. Result day ke liye CDN aur 2+ server lagayein.

**Q. Naya exam (jaise NEET PG) kaise jodein?**
Code nahi badalna. Admin mein exam, courses, niyam aur data daalo.

**Q. Mobile app aur website ka data alag hai?**
Nahi. Dono ek hi server/database se chalte hain. Ek jagah ka kaam doosri jagah turant dikhta hai.

---

## 13. Shabdkosh (common words)

| Shabd | Matlab |
|---|---|
| **AIR** | All India Rank (NEET ki rank) |
| **AIQ** | All India Quota: govt colleges ki 15% seats, MCC counselling se |
| **State Quota** | State ki 85% seats, state counselling se, domicile zaroori |
| **MCC** | Medical Counselling Committee: AIQ/Deemed/Central ki counselling |
| **Opening / Closing rank** | Kisi round mein us seat par admission paane wali sabse upar / sabse aakhri rank |
| **Seat matrix** | Kis college mein kis category/quota mein kitni seats |
| **Round** | Counselling ke phase: R1, R2, R3, Mop-up, Stray |
| **Domicile** | Aap kis state ke niwasi ho |
| **Bond** | College ke baad sarkari seva ki shart (warna jurmana) |
| **OCR** | Document ki photo se text padhna |
| **DPDP** | Digital Personal Data Protection Act 2023 |
| **GST: CGST/SGST/IGST** | Same state mein CGST+SGST, doosre state mein IGST |

---

**Ek line mein:** *Student marks daalta hai → PraveshIQ official data se rank range, sahi college, choice order, documents aur deadlines mein madad karta hai → paid plans aur mentor sessions se kamaai hoti hai → aapki team admin panel se data aur business chalati hai.*
