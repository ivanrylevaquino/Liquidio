<script setup>
// Public terms of service (linked from the login page and the Google OAuth consent screen).
const CONTACT_EMAIL = 'ivanrylevaquino@gmail.com'
const UPDATED = 'December 9, 2026'
</script>

<template>
  <article class="legal card">
    <h1>Liquidio Terms of Service</h1>
    <p class="muted">Last updated: {{ UPDATED }}</p>

    <p>
      Liquidio is an expense recording and liquidation reporting system for DOST-funded research projects
      at Cebu Institute of Technology – University (CIT-U), developed as a capstone project. By signing in
      you agree to these terms.
    </p>

    <h2>Who may use Liquidio</h2>
    <ul>
      <li>Only people given an account by the system administrator (project office staff, project heads and administrators).</li>
      <li>Your account is for you alone. Do not share your password; tell the administrator at once if you think someone else has used it.</li>
      <li>The administrator may change your role or deactivate your account at any time.</li>
    </ul>

    <h2>Using it properly</h2>
    <ul>
      <li>Record only genuine expenses of the projects you work on, and upload only the receipts that belong to them.</li>
      <li>Enter information truthfully and correct mistakes through the system (edit, return for revision) rather than around it.</li>
      <li>Do not try to reach data or functions your role does not allow, or to disrupt the service.</li>
      <li>Every sign-in and change is recorded in an activity log that cannot be edited, and may be reviewed for audit.</li>
    </ul>

    <h2>Suggestions are aids, not decisions</h2>
    <p>
      Values read from receipts (OCR), suggested funding sources, budget warnings and the optional AI report
      summary are there to save time. They can be wrong. The people who encode, approve and submit an expense
      or report remain responsible for checking it, and liquidation reports should be compared with the
      official DOST templates and requirements before submission.
    </p>

    <h2>Records and documents</h2>
    <p>
      Expense records, approvals and reports are kept as the project office's records. Receipt images are
      stored in the project office's Google Drive and are subject to Google's terms. Keep the paper originals
      as required by your office and by DOST / COA rules; Liquidio records where each one is filed but does
      not replace it. How personal data is handled is described in the
      <router-link to="/privacy">Privacy Policy</router-link>.
    </p>

    <h2>Availability</h2>
    <p>
      Liquidio runs on free hosting plans and is provided as is, without warranty. It may be slow, briefly
      unavailable or changed without notice. The project team is not liable for losses caused by the service
      being unavailable or by errors in suggested or extracted values.
    </p>

    <h2>Changes to these terms</h2>
    <p>
      These terms may be updated; the date at the top shows the latest version. Continuing to use Liquidio
      after a change means you accept the updated terms.
    </p>

    <h2>Contact</h2>
    <p>Questions about these terms: <a :href="`mailto:${CONTACT_EMAIL}`">{{ CONTACT_EMAIL }}</a>.</p>

    <p class="back"><router-link to="/">← Back to Liquidio</router-link></p>
  </article>
</template>

<style scoped>
.legal { max-width: 760px; margin: 0 auto; line-height: 1.6; }
.legal h1 { color: var(--ink); font-size: var(--fs-lg); font-weight: 600; margin-bottom: 0.2rem; }
.legal h2 { font-size: 1.1rem; margin: 1.3rem 0 0.4rem; color: var(--ink); }
.legal p { margin: 0.5rem 0; }
.legal ul { margin: 0.4rem 0 0.4rem 1.3rem; }
.legal li { margin: 0.25rem 0; }
.back { margin-top: 1.5rem; }
</style>
