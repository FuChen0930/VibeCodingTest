using BankTransfer.Core;

namespace BankTransfer.Tests;

public class TransferLimitTests
{
    [Fact]
    public void BT005_RejectsTransferAboveLimit()
    {
        var result = TransferService.Transfer(1000m, 200m, 501m);
        Assert.False(result.Success);
        Assert.Equal(1000m, result.FromBalance);
        Assert.Equal(200m, result.ToBalance);
    }
}
