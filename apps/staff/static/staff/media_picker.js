/*
 * Shared media picker (modal). Markup: staff/components/media_picker.html. Used by the menu item page (several
 * pictures) and, later, the popup form (one picture).
 *
 *   x-data="{ ...mediaPicker({ url, category, mode, onConfirm, onPick }), ...your own state }"
 *
 * url        grid endpoint (staff:media_picker or staff:menu_item_picker); takes ?q= &category= &page=
 * category   category slug the list starts on ('' = all)
 * mode       'multiple': tick several, then the footer button calls onConfirm(ids)
 *            'single':   the first pick closes the modal and calls onPick({id, name, url})
 * onConfirm / onPick run with `this` = the page's Alpine data, so they can use the page's own methods.
 */
function mediaPicker(config) {
  return {
    pickerOpen: false,
    pickerQ: '',
    pickerCat: config.category || '',
    pickerNext: null,
    pickerLoading: false,
    pickerBusy: false,
    pickerError: '',
    selected: [],
    openPicker() {
      this.selected = [];
      this.pickerError = '';
      this.pickerOpen = true;
      this.loadPicker(1);
    },
    async loadPicker(page) {
      const grid = document.getElementById('picker-grid');
      const params = new URLSearchParams({ q: this.pickerQ, category: this.pickerCat, page });
      this.pickerLoading = true;
      try {
        const response = await fetch(config.url + '?' + params);
        const html = await response.text();
        if (page === 1) grid.innerHTML = html; else grid.insertAdjacentHTML('beforeend', html);
        const more = grid.querySelector('.pk-more');
        this.pickerNext = more ? Number(more.dataset.next) : null;
        more?.remove();
        grid.querySelectorAll('.pk-card').forEach(card =>
          card.classList.toggle('is-selected', this.selected.includes(card.dataset.id)));
      } finally {
        this.pickerLoading = false;
      }
    },
    togglePick(event) {
      const card = event.target.closest('.pk-card');
      if (card === null || card.disabled) return;
      const id = card.dataset.id;
      if (config.mode === 'single') {
        this.pickerOpen = false;
        config.onPick.call(this, { id, name: card.dataset.name, url: card.dataset.url });
        return;
      }
      this.selected = this.selected.includes(id) ? this.selected.filter(x => x !== id) : [...this.selected, id];
      card.classList.toggle('is-selected', this.selected.includes(id));
    },
    async pickerConfirm() {
      this.pickerBusy = true;
      this.pickerError = '';
      try {
        await config.onConfirm.call(this, this.selected);
        this.pickerOpen = false;
      } catch (e) {
        this.pickerError = 'Could not add the pictures — please try again.';
      } finally {
        this.pickerBusy = false;
      }
    },
  };
}
