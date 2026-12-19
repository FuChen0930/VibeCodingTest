using BankTransfer.Core;

namespace BankTransfer.Tests;

public class TransferLimitBoundaryTests
{
    [Fact]
    public void BT005_AllowsTransferAtLimit()
    {
        var result = TransferService.Transfer(1000m, 200m, 500m);
        Assert.True(result.Success);
        Assert.Equal(500m, result.FromBalance);
        Assert.Equal(700m, result.ToBalance);
    }
}
