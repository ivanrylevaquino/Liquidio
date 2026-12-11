<script setup>
// Public privacy policy (required by Google before the OAuth app can be published).
const CONTACT_EMAIL = 'ivanrylevaquino@gmail.com'
const UPDATED = 'December 9, 2026'
</script>

<template>
  <article class="privacy card">
    <h1>Liquidio Privacy Policy</h1>
    <p class="muted">Last updated: {{ UPDATED }}</p>

    <p>
      Liquidio is a web system used by the project office of DOST-funded research projects at
      Cebu Institute of Technology – University (CIT-U) to record project expenses, keep receipts as
      supporting documents, and prepare DOST liquidation reports. Only accounts created by the
      system administrator can sign in.
    </p>

    <h2>What Liquidio stores</h2>
    <ul>
      <li><strong>User accounts:</strong> username, full name, optional email, role, and a hashed password (the password itself is never stored).</li>
      <li><strong>Expense records:</strong> receipt details such as date, vendor name, TIN and address, payor, amounts, OR/invoice number, budget line item and funding source.</li>
      <li><strong>Receipt images</strong> uploaded or photographed by staff, and the text read from them by OCR.</li>
      <li><strong>Activity log:</strong> who did what and when (for example sign-ins, edits, approvals, reports), including the IP address, kept for audit.</li>
      <li><strong>Usability survey answers</strong>, reported only as totals.</li>
    </ul>

    <h2>Where it is kept</h2>
    <ul>
      <li>The database runs on Supabase and the application on Render, both in their Singapore region.</li>
      <li>Receipt images are stored in the project office's Google Drive, in a folder named "Liquidio Receipts".</li>
    </ul>

    <h2>Google user data</h2>
    <p>
      When the project office connects its Google account, Liquidio asks only for the
      <code>drive.file</code> permission. With it, Liquidio can create files in that Google Drive and read
      or manage only the files it created; it cannot see any other file in the account. Liquidio uses this
      access solely to save receipt images and open them again as supporting documents for expense records.
      Google user data is not used for any other purpose, is not sold, is not shared with third parties
      except as needed to run the service described here, and is not used for advertising or to train AI models.
    </p>
    <p>
      Liquidio's use and transfer of information received from Google APIs adheres to the
      <a href="https://developers.google.com/terms/api-services-user-data-policy" target="_blank" rel="noopener noreferrer">Google API Services User Data Policy</a>,
      including the Limited Use requirements. Access can be revoked at any time at
      <a href="https://myaccount.google.com/permissions" target="_blank" rel="noopener noreferrer">myaccount.google.com/permissions</a>.
    </p>

    <h2>Optional report summary</h2>
    <p>
      If the administrator turns on the AI-written report summary, only report totals and budget line-item
      names are sent to the AI service. Vendor names, payors, user details and receipt images are never sent.
    </p>

    <h2>Who can see the data</h2>
    <p>
      Access inside Liquidio depends on the user's role (encoder, approver, administrator). The data is not
      sold or shared with anyone other than the hosting services listed above. Records are kept as long as
      they are needed for the project's liquidation and audit requirements.
    </p>

    <h2>Security</h2>
    <p>
      All traffic uses HTTPS. Passwords are stored as bcrypt hashes, sessions expire, repeated failed sign-ins
      are blocked for a time, and every change is recorded in an append-only activity log.
    </p>

    <h2>Contact</h2>
    <p>
      Questions, or requests to correct or delete personal data:
      <a :href="`mailto:${CONTACT_EMAIL}`">{{ CONTACT_EMAIL }}</a>.
    </p>

    <p>See also the <router-link to="/terms">Terms of Service</router-link>.</p>

    <p class="back"><router-link to="/">← Back to Liquidio</router-link></p>
  </article>
</template>

<style scoped>
.privacy { max-width: 760px; margin: 0 auto; line-height: 1.6; }
.privacy h1 { color: var(--ink); font-size: var(--fs-lg); font-weight: 600; margin-bottom: 0.2rem; }
.privacy h2 { font-size: 1.1rem; margin: 1.3rem 0 0.4rem; color: var(--ink); }
.privacy p { margin: 0.5rem 0; }
.privacy ul { margin: 0.4rem 0 0.4rem 1.3rem; }
.privacy li { margin: 0.25rem 0; }
.privacy code { background: var(--paper-warm); padding: 0.05rem 0.3rem; border-radius: var(--radius); font-size: 0.88em; }
.back { margin-top: 1.5rem; }
</style>
