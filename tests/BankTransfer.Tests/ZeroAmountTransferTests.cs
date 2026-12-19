using BankTransfer.Core;

namespace BankTransfer.Tests;

public class ZeroAmountTransferTests
{
    [Fact]
    public void BT003_RejectsZeroAmountTransfer()
    {
        var result = TransferService.Transfer(100m, 200m, 0m);

        Assert.False(result.Success);
        Assert.Equal(100m, result.FromBalance);
        Assert.Equal(200m, result.ToBalance);
    }
}
