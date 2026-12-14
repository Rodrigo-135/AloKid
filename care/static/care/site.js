const menu = document.querySelector('.menu-toggle');
const nav = document.querySelector('#navigation');
const account = document.querySelector('.user-menu');
function toggleMenu(open) {
  menu.setAttribute('aria-expanded', String(open));
  nav.classList.toggle('open', open);
  if (open) nav.querySelector('a').focus();
}
menu.addEventListener('click', () => toggleMenu(!nav.classList.contains('open')));
document.addEventListener('click', e => {
  if (!menu.contains(e.target)) toggleMenu(false);
  if (account && !account.contains(e.target)) account.open = false;
});
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  if (account?.open) {
    account.open = false;
    account.querySelector('summary').focus();
  } else if (nav.classList.contains('open')) {
    toggleMenu(false);
    menu.focus();
  }
});
document.querySelectorAll('[data-account]').forEach(button => {
  button.addEventListener('click', () => {
    const form = document.querySelector('#login-form');
    form.elements.username.value = button.dataset.account;
    form.elements.password.value = button.closest('[data-password]').dataset.password;
    form.querySelector('button').focus();
  });
});
const registration = document.querySelector('#registration');
if (registration) {
  const setRole = () => {
    const fields = document.querySelector('#carer-fields');
    fields.disabled = fields.hidden = registration.elements.role.value !== 'carer';
  };
  registration.addEventListener('change', setRole);
  setRole();
}
const schedule = document.querySelector('#request-form');
if (schedule) {
  const minutes = field => field.valueAsNumber / 60000;
  const estimate = () => {
    const duration = minutes(schedule.elements.end) - minutes(schedule.elements.start);
    const total = Math.round(Number(schedule.dataset.rate) * duration / 60);
    document.querySelector('#estimate').textContent = total > 0
      ? '$' + total.toLocaleString('es-CL') : 'Revisa el horario';
  };
  schedule.addEventListener('input', estimate);
  estimate();
}

// La interfaz nativa para editar sigue disponible con teclado y selectores del sistema.
document.querySelectorAll('input[type=date],input[type=time]').forEach(input => {
  const box = document.createElement('span');
  box.className = 'chile-format';
  input.before(box);
  const value = document.createElement('span');
  value.setAttribute('aria-hidden', 'true');
  box.append(input, value);
  const update = () => {
    value.textContent = input.type === 'date'
      ? input.value.split('-').reverse().join('-') : input.value.slice(0, 5);
    input.classList.toggle('has-value', Boolean(input.value));
  };
  input.addEventListener('input', update);
  input.addEventListener('change', update);
  window.addEventListener('pageshow', update);
  update();
});
