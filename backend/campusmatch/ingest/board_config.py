# Names are copied from approved entries in the public source register.
REVIEWED_COMPANY_NAMES = {
    ("lever", "omnidesigntech"): "Omni Design Technologies",
    ("lever", "hevodata"): "Hevo Data",
    ("lever", "merklescience"): "Merkle Science",
    ("lever", "drivetrain"): "Drivetrain",
    ("lever", "fampay"): "Fam",
    ("lever", "safe"): "Safe Security",
    ("lever", "zimperium"): "Zimperium",
    ("lever", "acceldata"): "Acceldata",
}


def public_boards(settings):
    return (
        ("greenhouse", settings.boards),
        ("lever", settings.lever_boards),
        ("ashby", settings.ashby_boards),
    )


def company_display_name(provider, board, source_name=None):
    reviewed = REVIEWED_COMPANY_NAMES.get((provider, board))
    return reviewed or source_name or "Employer"
