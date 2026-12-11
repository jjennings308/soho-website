/*
 * The staff popup form (staff/popup/form.html). Behaviour:
 *  - the picture, chosen with the shared media picker in single mode (staff/media_picker.js);
 *  - colour pickers and their hex boxes, and the colour preset buttons;
 *  - a preview: the form's current values are posted to staff:popup_preview, which returns the real popup component
 *    in a page that goes into the iframe (plan D20a). It refreshes a moment after anything changes;
 *  - a warning on leaving with unsaved changes.
 */
function popupForm() {
  const form = document.getElementById('popup-form');
  const read = name => (form.querySelector('[name=' + name + ']') || {}).value || '';
  return {
    ...mediaPicker({
      url: form.dataset.pickerUrl,
      category: '',
      mode: 'single',
      onPick(picked) {
        form.querySelector('[name=image]').value = picked.id;
        this.imageUrl = picked.url;
      },
    }),
    subscribeMode: read('subscribe_mode'),
    trigger: read('trigger'),
    viewport: 'desktop',
    imageUrl: form.dataset.imageUrl,
    previewError: '',
    leaving: true,
    lastSent: null,
    snapshot: '',

    init() {
      form.querySelectorAll('input[type=color]').forEach(picker => {
        const hex = document.getElementById(picker.id + '_hex');
        picker.addEventListener('input', () => { hex.value = picker.value; });
        hex.addEventListener('input', () => { if (/^#[0-9a-f]{6}$/i.test(hex.value)) picker.value = hex.value; });
      });
      // After the rich-text editor has started: it can tidy the HTML, which isn't a change by the person editing.
      setTimeout(() => { this.snapshot = this.serialize(); }, 2000);
      this.refreshPreview(true);
      // Polling catches everything, including the rich-text editor, which doesn't fire ordinary input events.
      setInterval(() => this.refreshPreview(false), 1200);
      window.addEventListener('beforeunload', event => {
        if (this.leaving && this.serialize() !== this.snapshot) event.preventDefault();
      });
      form.addEventListener('submit', () => { this.leaving = false; });
    },

    serialize() {
      const data = new FormData(form);
      data.delete('csrfmiddlewaretoken');
      return new URLSearchParams(data).toString();
    },

    clearImage() {
      form.querySelector('[name=image]').value = '';
      this.imageUrl = '';
    },

    // D3: picking the signup form switches "hide from people who already subscribed" on for you.
    modeChanged() {
      if (this.subscribeMode === 'form') form.querySelector('[name=hide_from_subscribers]').checked = true;
    },

    async refreshPreview(force) {
      const current = this.serialize();
      if (!force && current === this.lastSent) return;
      this.lastSent = current;
      const body = new FormData(form);
      body.append('popup_id', form.dataset.popupId || '');
      try {
        const response = await fetch(form.dataset.previewUrl, {
          method: 'POST',
          headers: { 'X-Requested-With': 'fetch' },
          body,
        });
        if (!response.ok) throw new Error(response.status);
        this.$refs.frame.srcdoc = await response.text();
        this.previewError = '';
      } catch (error) {
        this.previewError = 'The preview could not load. Your changes are still in the form.';
      }
    },
  };
}

// The colour preset buttons (staff/components/scheme_preset_button.html) call this.
function applyPreset(pk) {
  const presets = JSON.parse(document.getElementById('scheme-presets').textContent);
  const preset = presets[pk];
  if (!preset) return;
  Object.entries(preset).forEach(([name, value]) => {
    const picker = document.getElementById('id_' + name);
    const hex = document.getElementById('id_' + name + '_hex');
    if (picker) picker.value = value;
    if (hex) hex.value = value;
  });
}
