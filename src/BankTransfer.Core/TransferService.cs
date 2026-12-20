namespace BankTransfer.Core;

public static class TransferService
{
    private const decimal MaxTransferAmount = 500m;

    public static (bool Success, decimal FromBalance, decimal ToBalance) Transfer(
        decimal fromBalance,
        decimal toBalance,
        decimal amount)
    {
        if (amount <= 0m || amount > fromBalance || amount >= MaxTransferAmount)
        {
            return (false, fromBalance, toBalance);
        }

        return (true, fromBalance - amount, toBalance + amount);
    }
}
