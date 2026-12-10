import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { App } from '../App';

describe('Chikitsa legal, consent, and accessibility UI', () => {
  it('renders persistent medical disclaimer and upload consent gate', async () => {
    const user = userEvent.setup();
    render(<App />);

    expect(screen.getByRole('note', { name: /medical disclaimer/i })).toHaveTextContent(
      /does not diagnose, prescribe, or replace professional medical advice/i,
    );
    expect(screen.queryByRole('button', { name: /symptoms/i })).not.toBeInTheDocument();

    const fileInput = screen.getByLabelText(/select file or capture with camera/i);
    expect(fileInput).toHaveAttribute('accept', 'image/jpeg,image/png,application/pdf');
    expect(fileInput).toHaveAttribute('capture', 'environment');

    await user.click(screen.getByRole('button', { name: /review consent & upload/i }));
    expect(screen.getByRole('dialog')).toHaveTextContent(/DPDP Act 2023/i);
  });

  it('shows legal review placeholders on Privacy Policy and Terms pages', async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /privacy policy/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/PLACEHOLDER — LEGAL REVIEW REQUIRED/i);

    await user.click(screen.getByRole('button', { name: /terms/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/PLACEHOLDER — LEGAL REVIEW REQUIRED/i);
  });

  it('requires exact confirmation phrase before enabling account deletion', async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /privacy controls/i }));
    const deleteBtn = screen.getByRole('button', { name: /permanently delete my account/i });
    expect(deleteBtn).toBeDisabled();

    await user.type(screen.getByLabelText(/confirmation phrase/i), 'DELETE MY ACCOUNT');
    expect(deleteBtn).toBeEnabled();
  });
});
