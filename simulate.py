"""
Balance simulator: plays many games with a simple strategy and prints stats.

    python simulate.py            # 300 games
    python simulate.py 1000       # 1000 games

Use it after changing the numbers at the top of engine.py to check that:
  * a sensible player can reach the IPO,
  * careless players still crash sometimes.
"""
import random
import statistics
import sys

import engine


def smart_policy(p, rng):
    """Raise money when low, build whenever affordable, keep hype alive."""
    c = engine.level_cost(p)
    bn = engine.burn(p)
    rev = engine.revenue(p)
    net = rev - bn

    if p.pending:
        offer = engine.get_offer(p)
        # take the money if it covers a couple of levels, otherwise haggle once
        if offer["amount"] >= 1.5 * c or offer["negotiated"] or offer["equity"] > 25:
            return ("offer", "accept" if offer["amount"] >= 0.8 * c else "reject")
        return ("offer", "negotiate")

    price = engine.action_price
    low_cash = p.cash < 3 * c or (net < 0 and p.cash < 8 * -net)
    if low_cash:
        return ("pitch",)
    if p.hype < 30 and p.cash >= price(p, ("mkt", "tweet")) * 3:
        return ("do", "mkt", "tweet")
    if p.team < 2 and p.cash >= 3 * price(p, ("hire", "intern")) and net > -p.cash / 15:
        return ("do", "hire", "intern")
    if p.cash >= 1.3 * price(p, ("build", "polish")):
        return ("do", "build", "polish")
    return ("pitch",)


def reckless_policy(p, rng):
    """Random clicker - should usually go bankrupt."""
    if p.pending:
        return ("offer", rng.choice(["accept", "reject", "negotiate"]))
    options = [("pitch",)] + [("do", g, o[0]) for g, grp in __import__("content").GROUPS.items()
                              for o in grp["options"]]
    return rng.choice(options)


def play(policy, rng, max_actions=600):
    p = engine.new_player(1, "sim", engine.random_idea(rng), None, now=0)
    actions = 0
    while p.status == "active" and actions < max_actions:
        p.energy = engine.MAX_ENERGY      # ignore real-time energy in simulation
        move = policy(p, rng)
        if move[0] == "pitch":
            res = engine.start_pitch(p, rng)
        elif move[0] == "offer":
            res = engine.resolve_offer(p, move[1], rng)
        else:
            res = engine.do_action(p, move[1], move[2], rng)
        actions += 1
        if not res.ok:                    # e.g. could not afford it -> try pitching
            p.pending = ""
            engine.start_pitch(p, rng)
    return p, actions


def run(policy, name, games):
    rng = random.Random(42)
    results = {"ipo": 0, "crashed": 0, "active": 0, "acquired": 0}
    ipo_actions, crash_weeks, ipo_equity = [], [], []
    for _ in range(games):
        p, actions = play(policy, rng)
        results[p.status] += 1
        if p.status == "ipo":
            ipo_actions.append(actions)
            ipo_equity.append(p.equity)
        elif p.status == "crashed":
            crash_weeks.append(p.week)
    print(f"\n=== {name} ({games} games) ===")
    for k, v in results.items():
        print(f"  {k:9s} {v / games:6.1%}")
    if ipo_actions:
        print(f"  actions to IPO: median {statistics.median(ipo_actions):.0f}  "
              f"(min {min(ipo_actions)}, max {max(ipo_actions)})")
        print(f"  founder equity at IPO: median {statistics.median(ipo_equity):.1f}%")
    if crash_weeks:
        print(f"  weeks survived before crash: median {statistics.median(crash_weeks):.0f}")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    run(smart_policy, "Smart player", n)
    run(reckless_policy, "Random clicker", n)
