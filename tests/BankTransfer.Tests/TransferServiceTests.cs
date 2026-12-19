using BankTransfer.Core;

namespace BankTransfer.Tests;

public class TransferServiceTests
{
    [Fact]
    public void BT001_TransferFromAToB_UpdatesBalancesAndSucceeds()
    {
        const decimal openingBalanceA = 1000m;
        const decimal openingBalanceB = 200m;
        const decimal transferAmount = 300m;

        var result = TransferService.Transfer(openingBalanceA, openingBalanceB, transferAmount);

        Assert.Equal(700m, result.FromBalance);
        Assert.Equal(500m, result.ToBalance);
        Assert.True(result.Success);
    }

    [Fact]
    public void BT002_RejectsTransferWhenBalanceIsInsufficient()
    {
        var result = TransferService.Transfer(100m, 200m, 300m);

        Assert.Equal(100m, result.FromBalance);
        Assert.Equal(200m, result.ToBalance);
        Assert.False(result.Success);
    }
}
