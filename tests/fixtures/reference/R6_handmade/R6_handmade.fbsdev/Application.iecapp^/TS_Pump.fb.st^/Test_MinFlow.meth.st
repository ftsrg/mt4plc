METHOD Test_MinFlow
VAR_INPUT
END_VAR

CoUnit.TEST('Test_MinFlow');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// Arrange: exactly the minimum flow speed
sut.Demand := 20;
sut.Run := TRUE;

// Act
sut();

// Assert
AssertEquals_INT(20, sut.Speed, 'Test_MinFlow failed for Speed');
AssertEquals_BOOL(TRUE, sut.Flowing, 'Test_MinFlow failed for Flowing');

CoUnit.TEST_FINISHED();

END_METHOD
