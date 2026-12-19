using BankTransfer.Core;

namespace BankTransfer.Tests;

public class NegativeAmountTransferTests
{
    [Fact]
    public void BT004_RejectsNegativeAmountTransfer()
    {
        var result = TransferService.Transfer(100m, 200m, -50m);
        Assert.False(result.Success);
        Assert.Equal(100m, result.FromBalance);
        Assert.Equal(200m, result.ToBalance);
    }
}
