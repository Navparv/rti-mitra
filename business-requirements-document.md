This **Business Requirements Document (BRD) and Technical Specification** serves as the blueprint for **RTI GPT** (Projected Brand Name: **RTI Mitra**). It bridges the gap between the legal complexities of the Right to Information Act and modern AI-driven automation.

---

## **1. Executive Summary**

**RTI Mitra** is an AI-powered Legal-Tech platform designed to democratize the Right to Information Act (2005) in India. By utilizing Large Language Models (LLMs), the platform converts colloquial grievances into legally structured applications, identifies the correct Public Information Officer (PIO), and facilitates both digital and physical filing.

---

## **2. Business Requirements (BRD)**

### **2.1 Core Objectives**

* **Accessibility:** Provide a multilingual interface (Hindi, Marathi, English, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam, Odia, Assamese, Punjabi, Konkani, Manipuri) for rural and urban users.
* **Compliance:** Ensure 100% adherence to the RTI Act formatting to minimize rejections.
* **Logistics:** Offer a "Last-Mile" service where the platform prints, stamps, and posts the RTI.

### **2.2 User Personas**

* **The Rural Citizen:** Focused on local issues (Grampanchayat funds, water supply, ration cards).
* **The Activist/Journalist:** Needs a high-volume dashboard to track multiple requests across departments.
* **The Professional (Real Estate/Legal):** Needs specific data regarding land records and urban planning.

### **2.3 Revenue Streams**

1. **Tier 1 (Digital):** AI-generated PDF + PIO Address Lookup (**₹49**).
2. **Tier 2 (Full Service):** Printing + ₹10 Stamp + Registered Post + Tracking (**₹199**).
3. **Tier 3 (Enterprise/NGO):** Subscription-based dashboard for bulk tracking (**₹1,499/mo**).

---

## **3. Technical Specifications**

### **3.1 System Architecture**

The system follows a **Modular Monolith** architecture for rapid deployment:

* **Frontend:** Next.js (Optimized for mobile browsers).
* **Backend:** Python (FastAPI).
* **AI Engine:** OpenAI GPT-4o API via LangChain for prompt engineering.
* **Database:** PostgreSQL (for user data and RTI logs) + Pinecone (Vector database for PIO address lookup).
* **Storage:** AWS S3 (for storing generated PDF applications).

### **3.2 The AI Logic (Prompt Engineering)**

The core "intelligence" lies in a multi-step prompt chain:

1. **Intent Classifier:** Identifies if the user’s complaint falls under RTI or is a general grievance.
2. **Entity Extractor:** Extracts the Department, Date Range, and specific Location.
3. **Legal Refiner:** Rephrases "Why" questions into "Request for Records."
* *Input:* "Why is Lasalgaon road broken?"
* *Output:* "Provide the certified copy of the Work Order and Quality Inspection Report for Road ID #123."



### **3.3 The PIO Directory (The "Moat")**

Since no public API exists for PIO addresses, the system will use a **RAG (Retrieval-Augmented Generation)** approach:

* **Data Source:** Web-scraped data from state/central RTI portals and government directories.
* **Search:** A semantic search allows users to type "Lasalgaon water" and find "Public Information Officer, Grampanchayat Lasalgaon, Taluka Niphad."

### **3.4 Integration Points**

* **Payment Gateway:** Razorpay/PhonePe (UPI-heavy).
* **SMS/WhatsApp Gateway:** Twilio or Gupshup for status updates ("Your RTI has been posted!").
* **India Post API:** Integration with third-party logistics or manual tracking number entry.

---

## **4. Operational Plan & Suggestions**

### **4.1 The "Print-Hub" Strategy**

To manage Tier 2 (Physical Posting), you don't need a massive office.

* **Initial Phase:** Centralized printing at your home/office in Pune or Nashik.
* **Scale Phase:** Partner with local **CSC (Common Service Centers)** or Xerox shops. When an order is placed, the PDF is sent to the nearest partner shop to be printed and posted locally.

### **4.2 Marketing Tactics**

* **Hyper-Local SEO:** Create pages like "How to file RTI in Nashik" or "Lasalgaon Grampanchayat Fund Details."
* **WhatsApp Marketing:** Create a "RTI Tip of the Day" broadcast list to build trust.
* **Trust Building:** Offer the first "AI Draft" for free to build a user base.

### **4.3 Legal Safeguards**

* **Non-Legal Advice Clause:** Every generated document must carry a footer stating this is an AI-generated draft for informational purposes.
* **Data Privacy:** Implement strict data deletion policies to ensure users' sensitive complaints aren't leaked.

---

## **5. Next Step Checklist**

| Milestone | Task | Timeline |
| --- | --- | --- |
| **M1: Prototype** | Build a GPT-powered WhatsApp bot for basic drafting. | Week 1-2 |
| **M2: Database** | Collect 500 major PIO addresses for your target district. | Week 3 |
| **M3: MVP Launch** | Launch a landing page with UPI integration. | Week 4 |
| **M4: Marketing** | Run ₹500/day Meta Ads targeting Nashik/Niphad. | Week 5 |

**Would you like me to generate the "Privacy Policy" and "Terms of Service" specifically tailored for an RTI service to protect your startup?**