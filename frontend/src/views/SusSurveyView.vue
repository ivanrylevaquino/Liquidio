<script setup>
// REQ-406 / KPI K15: standard 10-item System Usability Scale questionnaire.
import { ref, computed } from 'vue'
import { apiJson } from '../services/api'

const ITEMS = [
  'I think that I would like to use this system frequently.',
  'I found the system unnecessarily complex.',
  'I thought the system was easy to use.',
  'I think that I would need the support of a technical person to be able to use this system.',
  'I found the various functions in this system were well integrated.',
  'I thought there was too much inconsistency in this system.',
  'I would imagine that most people would learn to use this system very quickly.',
  'I found the system very cumbersome to use.',
  'I felt very confident using the system.',
  'I needed to learn a lot of things before I could get going with this system.'
]
const answers = ref(Array(10).fill(null))
const comment = ref('')
const result = ref(null)
const error = ref('')
const complete = computed(() => answers.value.every(a => a !== null))

async function submit() {
  error.value = ''
  try {
    result.value = await apiJson('/api/sus', { method: 'POST', body: JSON.stringify({ answers: answers.value, comment: comment.value || null }) })
  } catch (e) {
    error.value = e.message
  }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Usability survey</h2>
        <p class="subtitle">Ten short statements about Liquidio. Answer each from 1 (strongly disagree) to 5 (strongly agree). Results are shown only as totals.</p>
      </div>
    </div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="result" class="alert alert-ok">Thank you. Your response was recorded.</div>
    <form v-else class="card" @submit.prevent="submit">
      <ol class="items">
        <li v-for="(text, i) in ITEMS" :key="i">
          <p>{{ text }}</p>
          <div class="scale" role="radiogroup" :aria-label="`Statement ${i + 1}`">
            <span class="small muted">Strongly disagree</span>
            <label v-for="v in 5" :key="v" class="opt">
              <input type="radio" :name="`q${i}`" :value="v" v-model="answers[i]" />
              <span>{{ v }}</span>
            </label>
            <span class="small muted">Strongly agree</span>
          </div>
        </li>
      </ol>
      <div class="form-group mt-md">
        <label for="sus-c">Comments (optional)</label>
        <textarea id="sus-c" class="textarea" rows="3" v-model="comment" maxlength="2000"></textarea>
      </div>
      <div class="toolbar toolbar-end mt-md">
        <button type="submit" class="btn btn-primary" :disabled="!complete">Submit</button>
      </div>
    </form>
  </div>
</template>

<style scoped>
.items { display: flex; flex-direction: column; gap: 0.9rem; padding-left: 1.2rem; }
.items p { margin-bottom: 0.3rem; }
.scale { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.opt { display: inline-flex; flex-direction: column; align-items: center; font-size: 0.8rem; cursor: pointer; }
.mt-md { margin-top: 0.8rem; }
.toolbar-end { justify-content: flex-end; }
</style>
