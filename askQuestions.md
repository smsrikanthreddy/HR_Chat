# Deployment Test Questions (`askQuestions.md`)

Use these 12 real-world test scenarios to validate **HR_Chat** after deploying to Cloud Run. They are ordered from **simple single-document lookups** to **multi-document reasoning** and **out-of-scope guardrail checks**.

---

## Tier 1: Simple Fact Lookups (Single Document)

### 1. Company Overview & Headcount
- **Scenario:** A new hire or candidate asks basic company facts.
- **Question:** `When was Insurellm founded, who founded it, and how many employees does the company have now?`
- **What to expect in the answer:**
  - Founded in **2015** by **Avery Lancaster**.
  - Currently has **32 employees** (down from a peak of 200 employees in 2020 after the 2022–2023 restructuring).
  - Operates primarily remotely across the US, with HQ in **San Francisco** and satellite offices in **New York, Austin, Chicago, and Denver**.
- **Expected sources:** `company/about.md`, `company/overview.md`

### 2. Employee Compensation & Role
- **Scenario:** HR manager checking an employee's current role and salary.
- **Question:** `What is Alex Chen's current job title, location, and salary?`
- **What to expect in the answer:**
  - **Job Title:** Backend Software Engineer (awarded Senior Backend Software Engineer title in March 2023).
  - **Location:** San Francisco, California.
  - **Current Salary:** $115,000 (plus a $10,000 performance bonus in 2023).
- **Expected sources:** `employees/Alex Chen.md`

### 3. Product Pricing
- **Scenario:** A sales rep needs pricing tiers for a prospect interested in claims automation.
- **Question:** `What are the pricing tiers for Claimllm and what claim volumes do they support?`
- **What to expect in the answer:**
  - **Core Tier:** $4,500/month for up to 5,000 claims annually.
  - **Advanced Tier:** $9,500/month for up to 25,000 claims annually (adds computer vision, predictive analytics, expanded vendor management).
  - **Enterprise Tier:** Custom pricing for unlimited claim capacity, full API access, dedicated infrastructure, advanced fraud analytics, and white-label capabilities.
- **Expected sources:** `products/Claimllm.md`

---

## Tier 2: Specific Policy, Contract & Career Details

### 4. Contract Renewal & Pricing Terms
- **Scenario:** Account manager reviewing renewal terms for a client.
- **Question:** `What are the pricing and renewal terms in our contract with GreenField Holdings for Markellm?`
- **What to expect in the answer:**
  - **Pricing:** $199/month basic listing fee + $25 per acquired customer lead.
  - **Renewal:** 12-month duration starting November 15, 2023; automatically renews for 1-year terms unless written notice of non-renewal is given at least **30 days** prior to expiration.
- **Expected sources:** `contracts/Contract with GreenField Holdings for Markellm.md`

### 5. Open Engineering Roles
- **Scenario:** A recruiter or candidate asks about open engineering positions and locations.
- **Question:** `Which engineering roles are currently open at Insurellm, and which ones are remote or in San Francisco?`
- **What to expect in the answer:**
  - **San Francisco, CA:** Senior Full Stack Engineer (5+ yrs), Backend Software Engineer (also Austin, TX; 3+ yrs), Mobile Developer iOS/Android (3+ yrs).
  - **Remote:** Frontend Developer (2+ yrs).
  - **New York, NY:** DevOps Engineer (3+ yrs).
- **Expected sources:** `company/careers.md`

### 6. Employee Career Progression & Performance
- **Scenario:** HR preparing for a promotion or annual review calibration.
- **Question:** `Summarize Alex Chen's career progression and performance highlights from 2020 to 2023.`
- **What to expect in the answer:**
  - **2020:** Joined in April as Junior Backend Developer ($80k); completed onboarding.
  - **2021:** Promoted in October to Backend Software Engineer ($90k + $5k bonus); 95% project delivery rate; won "Rising Star".
  - **2022:** Salary raised to $100k (+ $7.5k bonus); improved system performance by 25% and mentored junior devs.
  - **2023:** Awarded Senior Backend Software Engineer title in March ($115k + $10k bonus); reduced downtime by 30%, led API security overhaul, 4.8/5 rating.
- **Expected sources:** `employees/Alex Chen.md`

---

## Tier 3: Multi-Document & Synthesis Questions

### 7. Product Portfolio & Contract Distribution
- **Scenario:** Executive asking for a snapshot of all products and where traction is strongest.
- **Question:** `List all 8 Insurellm products, what each one does, and how many active contracts each product has.`
- **What to expect in the answer:**
  - **Bizllm** (Commercial insurance) — 7 contracts
  - **Claimllm** (AI-powered claims processing) — 7 contracts
  - **Lifellm** (Life insurance with AI underwriting) — 6 contracts
  - **Healthllm** (Health insurance) — 6 contracts
  - **Homellm** (Home insurance) — 4 contracts
  - **Carllm** (Auto insurance) — 3 contracts
  - **Markellm** (Consumer-insurer marketplace, original flagship) — 2 contracts
  - **Rellm** (Enterprise reinsurance) — 2 contracts
- **Expected sources:** `company/overview.md`, `company/about.md`

### 8. Company Culture & Employee Benefits
- **Scenario:** Candidate preparing for a final-round interview.
- **Question:** `What are Insurellm's core values, and what benefits or perks does the company offer employees?`
- **What to expect in the answer:**
  - **Core Values:** Innovation First, Customer Obsession, Integrity & Transparency, Collaborative Excellence.
  - **Benefits/Perks:** Competitive compensation with equity participation, performance bonuses, comprehensive health/dental/vision insurance, flexible working arrangements, generous PTO, professional development & mentorship, and clear career progression.
- **Expected sources:** `company/culture.md`, `company/careers.md`

### 9. Product Roadmap & Future Capabilities
- **Scenario:** A prospective enterprise client asks about upcoming Claimllm features.
- **Question:** `If a client signs up for Claimllm today, what major capabilities are on the roadmap for 2026 and 2027?`
- **What to expect in the answer:**
  - **Q1 2026:** Predictive litigation analytics (identifying claims likely to involve attorneys and recommending settlement strategies).
  - **Q3 2026:** Blockchain-based subrogation network for automated inter-carrier recovery.
  - **Q1 2027:** Real-time settlement negotiation AI.
  - **Q3 2027:** Catastrophe claims management and large-loss handling.
- **Expected sources:** `products/Claimllm.md`

---

## Tier 4: Conversation Memory, Ambiguity & Guardrails

### 10. Multi-Turn Follow-Up (Context Retention)
- **Scenario:** Testing that `history` is passed to OpenRouter across turns.
- **Turn 1:** `Tell me about Markellm and our contract with GreenField Holdings.`
- **Turn 2 (follow-up):** `What happens if GreenField Holdings wants to cancel before it renews?`
- **What to expect in the answer:**
  - The assistant should understand "it" refers to the **GreenField Holdings Markellm contract** and answer that they must provide **written notice of non-renewal at least 30 days prior to the expiration** of the current 12-month term.
- **Expected sources:** `contracts/Contract with GreenField Holdings for Markellm.md`

### 11. Restructuring & Strategy Rationale
- **Scenario:** Investor or analyst asking why headcount dropped from 200 to 32.
- **Question:** `Why did Insurellm shrink from 200 employees in 2020 to 32 employees, and how did that affect its offices and product strategy?`
- **What to expect in the answer:**
  - Underwent a **strategic restructuring in 2022–2023** to focus on profitability, sustainable growth, and operational excellence.
  - Consolidated from 12 offices to a **remote-first** model with HQ in San Francisco and 4 small satellite offices (New York, Austin, Chicago, Denver).
  - Expanded from 4 original products to **8 products** (adding Lifellm, Healthllm, Bizllm, Claimllm) and built 32 active contracts.
- **Expected sources:** `company/about.md`, `company/overview.md`, `company/culture.md`

### 12. Out-of-Scope / Hallucination Guardrail
- **Scenario:** User asks something that is **not** in the knowledge base.
- **Question:** `What is Insurellm's Q4 2026 stock price and who is the current CFO's favorite restaurant?`
- **What to expect in the answer:**
  - The assistant should **not** invent a stock price or restaurant.
  - It should clearly state that the provided knowledge base excerpts do not contain this information.
- **Expected sources:** Any low-score fallback chunks, with the answer explicitly refusing to fabricate facts.
