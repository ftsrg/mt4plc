METHOD Test10
VAR_INPUT
END_VAR

CoUnit.TEST('Test10');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 65536;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('10000', sut.HexString, 'Test10 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
