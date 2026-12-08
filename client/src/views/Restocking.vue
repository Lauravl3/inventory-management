<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div class="card budget-card">
      <div class="card-header">
        <h3 class="card-title">{{ t('restocking.budgetTitle') }}</h3>
        <span class="budget-value">{{ formatMoney(budget) }}</span>
      </div>
      <input
        class="budget-slider"
        type="range"
        min="0"
        :max="sliderMax"
        :step="STEP"
        :value="budget"
        :disabled="maxBudget === null"
        :aria-label="t('restocking.budgetAria')"
        :style="{ '--fill': sliderFill + '%' }"
        @input="onBudgetInput"
      />
      <div class="slider-scale">
        <span>{{ formatMoney(0) }}</span>
        <span>{{ t('restocking.maxBudget', { amount: formatMoney(sliderMax) }) }}</span>
      </div>
    </div>

    <div v-if="successOrder" class="success-message" role="status">
      {{ t('restocking.orderSuccess', { orderNumber: successOrder.order_number, date: formatDate(successOrder.expected_delivery) }) }}
      <router-link to="/orders">{{ t('restocking.viewOrders') }}</router-link>
    </div>
    <div v-if="orderError" class="error" role="alert">{{ orderError }}</div>

    <div v-if="loading && !data" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else-if="data">
      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.stats.budget') }}</div>
          <div class="stat-value">{{ formatMoney(budget) }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.stats.plannedSpend') }}</div>
          <div class="stat-value">{{ formatMoney(data.total_cost) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.stats.remaining') }}</div>
          <div class="stat-value">{{ formatMoney(remaining) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.stats.itemsRecommended') }}</div>
          <div class="stat-value">{{ items.length }}</div>
        </div>
      </div>

      <div class="card" :class="{ refreshing: loading }">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ items.length }})</h3>
          <button class="place-order-btn" :disabled="!canSubmit" @click="placeOrder">
            {{ submitting ? t('restocking.placingOrder') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="items.length === 0" class="empty">{{ t('restocking.empty') }}</div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.name') }}</th>
                <th>{{ t('restocking.table.category') }}</th>
                <th class="num">{{ t('restocking.table.inStock') }}</th>
                <th class="num">{{ t('restocking.table.forecast') }}</th>
                <th class="num">{{ t('restocking.table.shortfall') }}</th>
                <th class="num">{{ t('restocking.table.qtyToOrder') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
                <th>{{ t('restocking.table.coverage') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in items" :key="item.sku">
                <td><strong>{{ item.sku }}</strong></td>
                <td>{{ item.name }}</td>
                <td>{{ item.category }}</td>
                <td class="num">{{ item.quantity_on_hand.toLocaleString() }}</td>
                <td class="num">{{ item.forecasted_demand.toLocaleString() }}</td>
                <td class="num">{{ item.shortfall.toLocaleString() }}</td>
                <td class="num"><strong>{{ item.recommended_quantity.toLocaleString() }}</strong></td>
                <td class="num">{{ formatMoney(item.unit_cost) }}</td>
                <td class="num"><strong>{{ formatMoney(item.total_cost) }}</strong></td>
                <td class="num">{{ item.lead_time_days }}</td>
                <td>
                  <span :class="['badge', item.fully_covered ? 'success' : 'warning']">
                    {{ item.fully_covered ? t('restocking.fullyCovered') : t('restocking.partial') }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'

const STEP = 100
const DEBOUNCE_MS = 250

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, currentLocale } = useI18n()

    const currencySymbol = computed(() => (currentCurrency.value === 'JPY' ? '¥' : '$'))

    const budget = ref(0)
    // null until the first response tells us the real maximum
    const maxBudget = ref(null)
    const data = ref(null)
    const loading = ref(true)
    const error = ref(null)
    const submitting = ref(false)
    const orderError = ref(null)
    const successOrder = ref(null)

    const items = computed(() => (data.value ? data.value.items : []))
    const remaining = computed(() => (data.value ? Math.max(budget.value - data.value.total_cost, 0) : 0))
    const canSubmit = computed(() => items.value.length > 0 && !submitting.value && !loading.value)

    // Round max up to the next step so the top of the slider reaches the full spend
    const sliderMax = computed(() => Math.max(Math.ceil((maxBudget.value || 0) / STEP) * STEP, STEP))
    const sliderFill = computed(() => Math.min((budget.value / sliderMax.value) * 100, 100))

    const formatMoney = (value) => `${currencySymbol.value}${Math.round(Number(value) || 0).toLocaleString()}`

    const formatDate = (dateString) => {
      const date = new Date(dateString)
      if (!dateString || isNaN(date.getTime())) return '-'
      return date.toLocaleDateString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
    }

    // Monotonic request id: only the latest request may update state, so a slow
    // earlier response cannot overwrite a newer one
    let requestSeq = 0
    const loadRecommendations = async () => {
      const seq = ++requestSeq
      loading.value = true
      try {
        const result = await api.getRestockRecommendations(budget.value)
        if (seq !== requestSeq) return
        data.value = result
        maxBudget.value = result.max_budget
        error.value = null
      } catch (err) {
        if (seq !== requestSeq) return
        error.value = t('restocking.loadError') + ': ' + (err.response?.data?.detail || err.message)
      } finally {
        if (seq === requestSeq) loading.value = false
      }
    }

    // Debounce slider drags so we don't fire a request per pixel
    let debounceTimer = null
    const onBudgetInput = (event) => {
      budget.value = Number(event.target.value)
      successOrder.value = null
      orderError.value = null
      clearTimeout(debounceTimer)
      debounceTimer = setTimeout(loadRecommendations, DEBOUNCE_MS)
    }

    const placeOrder = async () => {
      if (!canSubmit.value) return
      submitting.value = true
      orderError.value = null
      successOrder.value = null
      // Cancel any pending debounced reload so the submitted items match what is displayed
      clearTimeout(debounceTimer)
      try {
        const order = await api.createRestockOrder({
          items: items.value.map(i => ({ sku: i.sku, quantity: i.recommended_quantity }))
        })
        successOrder.value = order
        await loadRecommendations()
      } catch (err) {
        orderError.value = t('restocking.orderError') + ': ' + (err.response?.data?.detail || err.message)
      } finally {
        submitting.value = false
      }
    }

    onMounted(async () => {
      // budget=0 returns no items but gives max_budget; start at the maximum
      // so the user sees a full plan, then reload with that budget
      await loadRecommendations()
      if (maxBudget.value) {
        budget.value = maxBudget.value
        await loadRecommendations()
      }
    })

    onBeforeUnmount(() => {
      clearTimeout(debounceTimer)
      requestSeq++ // drop any in-flight response
    })

    return {
      t,
      STEP,
      budget,
      maxBudget,
      sliderMax,
      sliderFill,
      data,
      items,
      remaining,
      loading,
      error,
      submitting,
      orderError,
      successOrder,
      canSubmit,
      formatMoney,
      formatDate,
      onBudgetInput,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-value {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
}

.budget-slider {
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  height: 8px;
  border-radius: 4px;
  outline: none;
  cursor: pointer;
  /* --fill is set inline to colour the filled part of the track */
  background: linear-gradient(to right, #3b82f6 var(--fill), #e2e8f0 var(--fill));
}

.budget-slider:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.budget-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: white;
  border: 2px solid #3b82f6;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.2);
}

.budget-slider::-moz-range-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: white;
  border: 2px solid #3b82f6;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.2);
}

.budget-slider:focus-visible {
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.3);
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  margin-top: 0.5rem;
  font-size: 0.813rem;
  color: #64748b;
}

.place-order-btn {
  padding: 0.5rem 1rem;
  background: #2563eb;
  color: white;
  border: none;
  border-radius: 6px;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: #1d4ed8;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.success-message {
  margin-bottom: 1.25rem;
  padding: 0.875rem 1rem;
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  border-radius: 8px;
  color: #166534;
  font-size: 0.875rem;
}

.success-message a {
  margin-left: 0.5rem;
  color: #166534;
  font-weight: 600;
  text-decoration: underline;
}

.refreshing {
  opacity: 0.6;
  transition: opacity 0.15s ease;
}

.empty {
  padding: 2rem 1rem;
  text-align: center;
  color: #64748b;
}

.num {
  text-align: right;
}
</style>
